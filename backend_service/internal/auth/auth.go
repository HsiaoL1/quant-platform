package auth

import (
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"strings"
	"sync"
	"time"

	"github.com/ethereum/go-ethereum/accounts"
	"github.com/ethereum/go-ethereum/common"
	"github.com/ethereum/go-ethereum/crypto"
	"github.com/golang-jwt/jwt/v5"
)

var (
	ErrInvalidAddress   = errors.New("invalid address")
	ErrNonceNotFound    = errors.New("nonce not found or already used")
	ErrNonceExpired     = errors.New("nonce expired")
	ErrInvalidSignature = errors.New("invalid signature")
	ErrInvalidToken     = errors.New("invalid or expired token")
)

const (
	nonceTTL          = 5 * time.Minute
	tokenIssuer       = "dqp-api"
	ContextAddressKey = "address"
)

type nonceEntry struct {
	message   string
	expiresAt time.Time
}

// Claims are the JWT claims issued after a successful wallet login.
type Claims struct {
	Address string `json:"address"`
	jwt.RegisteredClaims
}

// AuthService implements wallet-signature login (EIP-191 personal_sign) with
// one-time nonces and stateless HS256 JWTs.
type AuthService struct {
	secret []byte
	ttl    time.Duration
	now    func() time.Time

	mu     sync.Mutex
	nonces map[string]nonceEntry
}

// NewAuthService creates an auth service. A non-positive ttl defaults to 24h.
func NewAuthService(secret string, ttl time.Duration) *AuthService {
	if ttl <= 0 {
		ttl = 24 * time.Hour
	}
	return &AuthService{
		secret: []byte(secret),
		ttl:    ttl,
		now:    time.Now,
		nonces: make(map[string]nonceEntry),
	}
}

// Challenge creates a one-time nonce and the message the wallet must sign.
func (s *AuthService) Challenge(address string) (nonce, message string, expiresAt time.Time, err error) {
	addr, err := normalizeAddress(address)
	if err != nil {
		return "", "", time.Time{}, err
	}

	raw := make([]byte, 16)
	if _, err := rand.Read(raw); err != nil {
		return "", "", time.Time{}, err
	}
	nonce = hex.EncodeToString(raw)

	now := s.now().UTC()
	expiresAt = now.Add(nonceTTL)
	message = fmt.Sprintf(
		"Sign in to DeFi Quant Platform\n\nAddress: %s\nNonce: %s\nIssued At: %s",
		addr, nonce, now.Format(time.RFC3339),
	)

	s.mu.Lock()
	s.nonces[addr] = nonceEntry{message: message, expiresAt: expiresAt}
	s.mu.Unlock()

	return nonce, message, expiresAt, nil
}

// Login verifies the signature for the outstanding challenge and issues a JWT.
// The nonce is single-use and is consumed on every login attempt.
func (s *AuthService) Login(address, signature string) (token string, expiresAt time.Time, err error) {
	addr, err := normalizeAddress(address)
	if err != nil {
		return "", time.Time{}, err
	}

	s.mu.Lock()
	entry, ok := s.nonces[addr]
	delete(s.nonces, addr)
	s.mu.Unlock()

	if !ok {
		return "", time.Time{}, ErrNonceNotFound
	}
	if s.now().After(entry.expiresAt) {
		return "", time.Time{}, ErrNonceExpired
	}
	if err := verifySignature(addr, entry.message, signature); err != nil {
		return "", time.Time{}, err
	}

	now := s.now().UTC()
	expiresAt = now.Add(s.ttl)
	claims := Claims{
		Address: addr,
		RegisteredClaims: jwt.RegisteredClaims{
			Issuer:    tokenIssuer,
			Subject:   addr,
			IssuedAt:  jwt.NewNumericDate(now),
			ExpiresAt: jwt.NewNumericDate(expiresAt),
		},
	}

	signed, err := jwt.NewWithClaims(jwt.SigningMethodHS256, claims).SignedString(s.secret)
	if err != nil {
		return "", time.Time{}, err
	}
	return signed, expiresAt, nil
}

// VerifyToken parses and validates a JWT issued by Login.
func (s *AuthService) VerifyToken(tokenString string) (*Claims, error) {
	claims := &Claims{}
	token, err := jwt.ParseWithClaims(
		tokenString,
		claims,
		func(t *jwt.Token) (any, error) {
			if _, ok := t.Method.(*jwt.SigningMethodHMAC); !ok {
				return nil, ErrInvalidToken
			}
			return s.secret, nil
		},
		jwt.WithIssuer(tokenIssuer),
		jwt.WithValidMethods([]string{jwt.SigningMethodHS256.Alg()}),
	)
	if err != nil || !token.Valid || claims.Address == "" {
		return nil, ErrInvalidToken
	}
	return claims, nil
}

func verifySignature(expectedAddr, message, signature string) error {
	sigHex := strings.TrimPrefix(strings.TrimSpace(signature), "0x")
	sigBytes, err := hex.DecodeString(sigHex)
	if err != nil || len(sigBytes) != 65 {
		return ErrInvalidSignature
	}
	// go-ethereum expects the recovery id in {0,1}; wallets usually return {27,28}.
	if sigBytes[64] >= 27 {
		sigBytes[64] -= 27
	}
	if sigBytes[64] > 1 {
		return ErrInvalidSignature
	}

	hash := accounts.TextHash([]byte(message))
	pubKey, err := crypto.SigToPub(hash, sigBytes)
	if err != nil {
		return ErrInvalidSignature
	}
	recovered := strings.ToLower(crypto.PubkeyToAddress(*pubKey).Hex())
	if recovered != expectedAddr {
		return ErrInvalidSignature
	}
	return nil
}

func normalizeAddress(address string) (string, error) {
	addr := strings.TrimSpace(address)
	if !common.IsHexAddress(addr) {
		return "", ErrInvalidAddress
	}
	return strings.ToLower(common.HexToAddress(addr).Hex()), nil
}
