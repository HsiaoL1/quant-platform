package handlers

import (
	"errors"
	"net/http"

	"github.com/gin-gonic/gin"

	"backend_service/internal/auth"
	"backend_service/internal/types"
)

// AuthHandler exposes wallet-signature login endpoints.
type AuthHandler struct {
	svc *auth.AuthService
}

// NewAuthHandler wires an AuthService into HTTP handlers.
func NewAuthHandler(svc *auth.AuthService) *AuthHandler {
	return &AuthHandler{svc: svc}
}

// Challenge handles POST /api/v1/auth/challenge.
func (h *AuthHandler) Challenge(c *gin.Context) {
	var req types.AuthChallengeRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, types.ErrorResponse{Error: err.Error()})
		return
	}

	nonce, message, expiresAt, err := h.svc.Challenge(req.Address)
	if err != nil {
		if errors.Is(err, auth.ErrInvalidAddress) {
			c.JSON(http.StatusBadRequest, types.ErrorResponse{Error: err.Error()})
			return
		}
		c.JSON(http.StatusInternalServerError, types.ErrorResponse{Error: "internal server error"})
		return
	}

	c.JSON(http.StatusOK, types.AuthChallengeResponse{
		Nonce:     nonce,
		Message:   message,
		ExpiresAt: expiresAt,
	})
}

// Login handles POST /api/v1/auth/login.
func (h *AuthHandler) Login(c *gin.Context) {
	var req types.AuthLoginRequest
	if err := c.ShouldBindJSON(&req); err != nil {
		c.JSON(http.StatusBadRequest, types.ErrorResponse{Error: err.Error()})
		return
	}

	token, expiresAt, err := h.svc.Login(req.Address, req.Signature)
	if err != nil {
		switch {
		case errors.Is(err, auth.ErrInvalidAddress):
			c.JSON(http.StatusBadRequest, types.ErrorResponse{Error: err.Error()})
		case errors.Is(err, auth.ErrNonceNotFound), errors.Is(err, auth.ErrNonceExpired), errors.Is(err, auth.ErrInvalidSignature):
			c.JSON(http.StatusUnauthorized, types.ErrorResponse{Error: err.Error()})
		default:
			c.JSON(http.StatusInternalServerError, types.ErrorResponse{Error: "internal server error"})
		}
		return
	}

	c.JSON(http.StatusOK, types.AuthLoginResponse{
		Token:     token,
		Address:   req.Address,
		ExpiresAt: expiresAt,
	})
}

// Me handles GET /api/v1/me for authenticated wallet addresses.
func (h *AuthHandler) Me(c *gin.Context) {
	address := c.GetString(auth.ContextAddressKey)
	c.JSON(http.StatusOK, types.MeResponse{Address: address})
}
