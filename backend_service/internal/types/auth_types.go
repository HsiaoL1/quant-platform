package types

import "time"

// AuthChallengeRequest is the payload for POST /api/v1/auth/challenge.
type AuthChallengeRequest struct {
	Address string `json:"address" binding:"required"`
}

// AuthChallengeResponse is returned by POST /api/v1/auth/challenge.
type AuthChallengeResponse struct {
	Nonce     string    `json:"nonce"`
	Message   string    `json:"message"`
	ExpiresAt time.Time `json:"expires_at"`
}

// AuthLoginRequest is the payload for POST /api/v1/auth/login.
type AuthLoginRequest struct {
	Address   string `json:"address" binding:"required"`
	Signature string `json:"signature" binding:"required"`
}

// AuthLoginResponse is returned by POST /api/v1/auth/login.
type AuthLoginResponse struct {
	Token     string    `json:"token"`
	Address   string    `json:"address"`
	ExpiresAt time.Time `json:"expires_at"`
}

// MeResponse is returned by GET /api/v1/me.
type MeResponse struct {
	Address string `json:"address"`
}
