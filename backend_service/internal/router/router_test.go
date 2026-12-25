package router

import (
	"encoding/hex"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/ethereum/go-ethereum/accounts"
	"github.com/ethereum/go-ethereum/crypto"
	"github.com/gin-gonic/gin"

	"backend_service/internal/auth"
	"backend_service/internal/handlers"
	"backend_service/internal/model"
	"backend_service/internal/repository"
	"backend_service/internal/service"
)

func newTestRouter() (*gin.Engine, *auth.AuthService) {
	return newTestRouterWithQuant("")
}

func newTestRouterWithQuant(quantURL string) (*gin.Engine, *auth.AuthService) {
	gin.SetMode(gin.TestMode)
	authSvc := auth.NewAuthService("test-secret", time.Hour)
	userSvc := service.NewUserService(repository.NewMemoryUserRepository())
	backtestHandler := handlers.NewBacktestHandler(quantURL)
	return SetupRoutes(userSvc, authSvc, backtestHandler), authSvc
}

func doRequest(t *testing.T, r *gin.Engine, method, path, body, token string) *httptest.ResponseRecorder {
	t.Helper()
	req := httptest.NewRequest(method, path, strings.NewReader(body))
	if body != "" {
		req.Header.Set("Content-Type", "application/json")
	}
	if token != "" {
		req.Header.Set("Authorization", "Bearer "+token)
	}
	w := httptest.NewRecorder()
	r.ServeHTTP(w, req)
	return w
}

// login performs the full challenge/sign/login flow and returns the JWT and address.
func login(t *testing.T, r *gin.Engine) (string, string) {
	t.Helper()

	key, err := crypto.GenerateKey()
	if err != nil {
		t.Fatalf("generate key: %v", err)
	}
	addr := crypto.PubkeyToAddress(key.PublicKey).Hex()

	w := doRequest(t, r, http.MethodPost, "/api/v1/auth/challenge", fmt.Sprintf(`{"address":%q}`, addr), "")
	if w.Code != http.StatusOK {
		t.Fatalf("challenge: expected 200, got %d body=%s", w.Code, w.Body.String())
	}
	var ch struct {
		Nonce   string `json:"nonce"`
		Message string `json:"message"`
	}
	if err := json.Unmarshal(w.Body.Bytes(), &ch); err != nil {
		t.Fatalf("decode challenge: %v", err)
	}

	sig, err := crypto.Sign(accounts.TextHash([]byte(ch.Message)), key)
	if err != nil {
		t.Fatalf("sign: %v", err)
	}
	body := fmt.Sprintf(`{"address":%q,"signature":"0x%s"}`, addr, hex.EncodeToString(sig))
	w = doRequest(t, r, http.MethodPost, "/api/v1/auth/login", body, "")
	if w.Code != http.StatusOK {
		t.Fatalf("login: expected 200, got %d body=%s", w.Code, w.Body.String())
	}
	var res struct {
		Token   string `json:"token"`
		Address string `json:"address"`
	}
	if err := json.Unmarshal(w.Body.Bytes(), &res); err != nil {
		t.Fatalf("decode login: %v", err)
	}
	if res.Token == "" {
		t.Fatalf("empty token")
	}
	return res.Token, addr
}

func TestHealthz(t *testing.T) {
	r, _ := newTestRouter()
	w := doRequest(t, r, http.MethodGet, "/healthz", "", "")
	if w.Code != http.StatusOK {
		t.Fatalf("expected 200, got %d", w.Code)
	}
}

func TestProtectedRoutesRequireAuth(t *testing.T) {
	r, _ := newTestRouter()

	w := doRequest(t, r, http.MethodGet, "/api/v1/users", "", "")
	if w.Code != http.StatusUnauthorized {
		t.Fatalf("expected 401 without token, got %d", w.Code)
	}
	w = doRequest(t, r, http.MethodGet, "/api/v1/me", "", "not-a-jwt")
	if w.Code != http.StatusUnauthorized {
		t.Fatalf("expected 401 with invalid token, got %d", w.Code)
	}

	w = doRequest(t, r, http.MethodPost, "/api/v1/auth/login", `{"address":"0x0000000000000000000000000000000000000001","signature":"0x1234"}`, "")
	if w.Code != http.StatusUnauthorized {
		t.Fatalf("expected 401 for login without challenge, got %d", w.Code)
	}
}

func TestMeEndpoint(t *testing.T) {
	r, _ := newTestRouter()
	token, addr := login(t, r)

	w := doRequest(t, r, http.MethodGet, "/api/v1/me", "", token)
	if w.Code != http.StatusOK {
		t.Fatalf("me: expected 200, got %d body=%s", w.Code, w.Body.String())
	}
	var me struct {
		Address string `json:"address"`
	}
	if err := json.Unmarshal(w.Body.Bytes(), &me); err != nil {
		t.Fatalf("decode me: %v", err)
	}
	if !strings.EqualFold(me.Address, addr) {
		t.Fatalf("expected address %s, got %s", strings.ToLower(addr), me.Address)
	}
}

func TestUserLifecycle(t *testing.T) {
	r, _ := newTestRouter()
	token, addr := login(t, r)

	w := doRequest(t, r, http.MethodPost, "/api/v1/users", `{"name":"Alice","email":"alice@example.com"}`, token)
	if w.Code != http.StatusCreated {
		t.Fatalf("create: expected 201, got %d body=%s", w.Code, w.Body.String())
	}
	var created model.User
	if err := json.Unmarshal(w.Body.Bytes(), &created); err != nil {
		t.Fatalf("decode create: %v", err)
	}
	if created.ID == "" || created.Email != "alice@example.com" {
		t.Fatalf("unexpected created user: %+v", created)
	}
	if created.WalletAddress != strings.ToLower(addr) {
		t.Fatalf("expected wallet %s, got %s", strings.ToLower(addr), created.WalletAddress)
	}

	// Another wallet cannot access this user
	otherToken, _ := login(t, r)
	w = doRequest(t, r, http.MethodGet, "/api/v1/users/"+created.ID, "", otherToken)
	if w.Code != http.StatusForbidden {
		t.Fatalf("get by other wallet: expected 403, got %d", w.Code)
	}
	w = doRequest(t, r, http.MethodPut, "/api/v1/users/"+created.ID, `{"name":"Hacked"}`, otherToken)
	if w.Code != http.StatusForbidden {
		t.Fatalf("update by other wallet: expected 403, got %d", w.Code)
	}
	w = doRequest(t, r, http.MethodDelete, "/api/v1/users/"+created.ID, "", otherToken)
	if w.Code != http.StatusForbidden {
		t.Fatalf("delete by other wallet: expected 403, got %d", w.Code)
	}
	w = doRequest(t, r, http.MethodGet, "/api/v1/users", "", otherToken)
	if w.Code != http.StatusOK {
		t.Fatalf("list by other wallet: expected 200, got %d", w.Code)
	}
	var otherUsers []model.User
	if err := json.Unmarshal(w.Body.Bytes(), &otherUsers); err != nil || len(otherUsers) != 0 {
		t.Fatalf("expected empty list for other wallet, got %+v, %v", otherUsers, err)
	}

	// Duplicate email -> 409
	w = doRequest(t, r, http.MethodPost, "/api/v1/users", `{"name":"Alice2","email":"alice@example.com"}`, token)
	if w.Code != http.StatusConflict {
		t.Fatalf("duplicate: expected 409, got %d", w.Code)
	}

	// Invalid payload -> 400
	w = doRequest(t, r, http.MethodPost, "/api/v1/users", `{"name":"NoEmail"}`, token)
	if w.Code != http.StatusBadRequest {
		t.Fatalf("invalid: expected 400, got %d", w.Code)
	}

	w = doRequest(t, r, http.MethodGet, "/api/v1/users/"+created.ID, "", token)
	if w.Code != http.StatusOK {
		t.Fatalf("get: expected 200, got %d", w.Code)
	}

	w = doRequest(t, r, http.MethodPut, "/api/v1/users/"+created.ID, `{"name":"Alice Updated"}`, token)
	if w.Code != http.StatusOK {
		t.Fatalf("update: expected 200, got %d body=%s", w.Code, w.Body.String())
	}
	var updated model.User
	if err := json.Unmarshal(w.Body.Bytes(), &updated); err != nil {
		t.Fatalf("decode update: %v", err)
	}
	if updated.Name != "Alice Updated" {
		t.Fatalf("unexpected updated user: %+v", updated)
	}

	w = doRequest(t, r, http.MethodGet, "/api/v1/users", "", token)
	if w.Code != http.StatusOK {
		t.Fatalf("list: expected 200, got %d", w.Code)
	}
	var users []model.User
	if err := json.Unmarshal(w.Body.Bytes(), &users); err != nil || len(users) != 1 {
		t.Fatalf("decode list: %v users=%+v", err, users)
	}

	w = doRequest(t, r, http.MethodDelete, "/api/v1/users/"+created.ID, "", token)
	if w.Code != http.StatusNoContent {
		t.Fatalf("delete: expected 204, got %d", w.Code)
	}

	w = doRequest(t, r, http.MethodGet, "/api/v1/users/"+created.ID, "", token)
	if w.Code != http.StatusNotFound {
		t.Fatalf("get deleted: expected 404, got %d", w.Code)
	}
}

func TestBacktestRequiresAuthAndProxy(t *testing.T) {
	r, _ := newTestRouter()
	token, _ := login(t, r)

	// Not requires token
	w := doRequest(t, r, http.MethodPost, "/api/v1/backtests", `{"strategy":"dual_ma"}`, "")
	if w.Code != http.StatusUnauthorized {
		t.Fatalf("expected 401 without token, got %d", w.Code)
	}

	// Quant engine not configured -> 503
	w = doRequest(t, r, http.MethodPost, "/api/v1/backtests", `{"strategy":"dual_ma"}`, token)
	if w.Code != http.StatusServiceUnavailable {
		t.Fatalf("expected 503 when quant engine disabled, got %d", w.Code)
	}
}

func TestBacktestProxySuccessAndFailure(t *testing.T) {
	mockQuant := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		if req.Method != http.MethodPost || req.URL.Path != "/backtest" {
			t.Errorf("unexpected upstream call: %s %s", req.Method, req.URL.Path)
		}
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"strategy":"dual_ma(10,30)","fills":4,"final_equity":12345.6}`))
	}))
	defer mockQuant.Close()

	r, _ := newTestRouterWithQuant(mockQuant.URL)
	token, _ := login(t, r)

	w := doRequest(t, r, http.MethodPost, "/api/v1/backtests", `{"strategy":"dual_ma","bars":100}`, token)
	if w.Code != http.StatusOK {
		t.Fatalf("expected 200, got %d body=%s", w.Code, w.Body.String())
	}
	var resp struct {
		Strategy    string  `json:"strategy"`
		Fills       int     `json:"fills"`
		FinalEquity float64 `json:"final_equity"`
	}
	if err := json.Unmarshal(w.Body.Bytes(), &resp); err != nil {
		t.Fatalf("decode backtest response: %v", err)
	}
	if resp.Fills != 4 || resp.FinalEquity != 12345.6 {
		t.Fatalf("unexpected proxied response: %+v", resp)
	}

	// Upstream down -> 502
	mockQuant.Close()
	w = doRequest(t, r, http.MethodPost, "/api/v1/backtests", `{"strategy":"dual_ma"}`, token)
	if w.Code != http.StatusBadGateway {
		t.Fatalf("expected 502 when upstream is down, got %d", w.Code)
	}
}
