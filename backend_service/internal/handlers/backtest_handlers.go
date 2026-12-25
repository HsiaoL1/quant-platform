package handlers

import (
	"bytes"
	"io"
	"net/http"
	"strings"
	"time"

	"github.com/gin-gonic/gin"

	"backend_service/internal/types"
)

const (
	maxBacktestRequestBody  = 1 << 20 // 1 MiB
	maxBacktestResponseBody = 5 << 20 // 5 MiB
)

// BacktestHandler proxies backtest requests to the Python quant engine HTTP API.
type BacktestHandler struct {
	baseURL string
	client  *http.Client
}

// NewBacktestHandler creates a proxy handler for the given quant engine base
// URL. An empty base URL disables the endpoint (returns 503).
func NewBacktestHandler(baseURL string) *BacktestHandler {
	return &BacktestHandler{
		baseURL: strings.TrimRight(strings.TrimSpace(baseURL), "/"),
		client:  &http.Client{Timeout: 30 * time.Second},
	}
}

// Run handles POST /api/v1/backtests.
func (h *BacktestHandler) Run(c *gin.Context) {
	if h.baseURL == "" {
		c.JSON(http.StatusServiceUnavailable, types.ErrorResponse{Error: "quant engine is not configured"})
		return
	}

	body, err := io.ReadAll(io.LimitReader(c.Request.Body, maxBacktestRequestBody+1))
	if err != nil {
		c.JSON(http.StatusBadRequest, types.ErrorResponse{Error: "failed to read request body"})
		return
	}
	if len(body) > maxBacktestRequestBody {
		c.JSON(http.StatusRequestEntityTooLarge, types.ErrorResponse{Error: "request body too large"})
		return
	}
	if len(bytes.TrimSpace(body)) == 0 {
		c.JSON(http.StatusBadRequest, types.ErrorResponse{Error: "request body is required"})
		return
	}

	req, err := http.NewRequestWithContext(
		c.Request.Context(),
		http.MethodPost,
		h.baseURL+"/backtest",
		bytes.NewReader(body),
	)
	if err != nil {
		c.JSON(http.StatusInternalServerError, types.ErrorResponse{Error: "failed to build upstream request"})
		return
	}
	req.Header.Set("Content-Type", "application/json")

	resp, err := h.client.Do(req)
	if err != nil {
		c.JSON(http.StatusBadGateway, types.ErrorResponse{Error: "quant engine request failed"})
		return
	}
	defer resp.Body.Close()

	respBody, err := io.ReadAll(io.LimitReader(resp.Body, maxBacktestResponseBody))
	if err != nil {
		c.JSON(http.StatusBadGateway, types.ErrorResponse{Error: "failed to read quant engine response"})
		return
	}

	contentType := resp.Header.Get("Content-Type")
	if contentType == "" {
		contentType = "application/json"
	}
	c.Data(resp.StatusCode, contentType, respBody)
}
