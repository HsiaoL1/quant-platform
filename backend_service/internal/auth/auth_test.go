package auth

import (
	"encoding/hex"
	"errors"
	"strings"
	"testing"
	"time"

	"github.com/ethereum/go-ethereum/accounts"
	"github.com/ethereum/go-ethereum/crypto"
)

func TestChallengeLoginFlow(t *testing.T) {
	key, err := crypto.GenerateKey()
	if err != nil {
		t.Fatalf("generate key: %v", err)
	}
	addr := crypto.PubkeyToAddress(key.PublicKey).Hex()
	svc := NewAuthService("test-secret", time.Hour)

	nonce, message, expiresAt, err := svc.Challenge(addr)
	if err != nil {
		t.Fatalf("challenge: %v", err)
	}
	if nonce == "" || !strings.Contains(message, nonce) || !expiresAt.After(time.Now()) {
		t.Fatalf("unexpected challenge: nonce=%q message=%q expiresAt=%v", nonce, message, expiresAt)
	}

	sig, err := crypto.Sign(accounts.TextHash([]byte(message)), key)
	if err != nil {
		t.Fatalf("sign: %v", err)
	}
	token, tokenExp, err := svc.Login(addr, "0x"+hex.EncodeToString(sig))
	if err != nil {
		t.Fatalf("login: %v", err)
	}
	if token == "" || !tokenExp.After(time.Now()) {
		t.Fatalf("unexpected token result: exp=%v", tokenExp)
	}

	claims, err := svc.VerifyToken(token)
	if err != nil {
		t.Fatalf("verify token: %v", err)
	}
	if claims.Address != strings.ToLower(addr) {
		t.Fatalf("expected address %s, got %s", strings.ToLower(addr), claims.Address)
	}

	// Nonce is single-use
	if _, _, err := svc.Login(addr, "0x"+hex.EncodeToString(sig)); !errors.Is(err, ErrNonceNotFound) {
		t.Fatalf("expected ErrNonceNotFound on replay, got %v", err)
	}
}

func TestChallengeRejectsInvalidAddress(t *testing.T) {
	svc := NewAuthService("test-secret", time.Hour)
	if _, _, _, err := svc.Challenge("not-an-address"); !errors.Is(err, ErrInvalidAddress) {
		t.Fatalf("expected ErrInvalidAddress, got %v", err)
	}
}

func TestLoginRejectsBadSignature(t *testing.T) {
	ownerKey, _ := crypto.GenerateKey()
	ownerAddr := crypto.PubkeyToAddress(ownerKey.PublicKey).Hex()
	otherKey, _ := crypto.GenerateKey()
	svc := NewAuthService("test-secret", time.Hour)

	_, message, _, err := svc.Challenge(ownerAddr)
	if err != nil {
		t.Fatalf("challenge: %v", err)
	}
	forged, _ := crypto.Sign(accounts.TextHash([]byte(message)), otherKey)
	if _, _, err := svc.Login(ownerAddr, "0x"+hex.EncodeToString(forged)); !errors.Is(err, ErrInvalidSignature) {
		t.Fatalf("expected ErrInvalidSignature, got %v", err)
	}

	// A failed attempt still consumes the nonce
	valid, _ := crypto.Sign(accounts.TextHash([]byte(message)), ownerKey)
	if _, _, err := svc.Login(ownerAddr, "0x"+hex.EncodeToString(valid)); !errors.Is(err, ErrNonceNotFound) {
		t.Fatalf("expected consumed nonce after failed attempt, got %v", err)
	}

	// Malformed signature length
	if _, _, _, err := svc.Challenge(ownerAddr); err != nil {
		t.Fatalf("challenge: %v", err)
	}
	if _, _, err := svc.Login(ownerAddr, "0x1234"); !errors.Is(err, ErrInvalidSignature) {
		t.Fatalf("expected ErrInvalidSignature for malformed sig, got %v", err)
	}
}

func TestLoginRejectsExpiredNonce(t *testing.T) {
	key, _ := crypto.GenerateKey()
	addr := crypto.PubkeyToAddress(key.PublicKey).Hex()
	svc := NewAuthService("test-secret", time.Hour)

	current := time.Now()
	svc.now = func() time.Time { return current }

	_, message, _, err := svc.Challenge(addr)
	if err != nil {
		t.Fatalf("challenge: %v", err)
	}
	sig, _ := crypto.Sign(accounts.TextHash([]byte(message)), key)

	current = current.Add(nonceTTL + time.Second)
	if _, _, err := svc.Login(addr, "0x"+hex.EncodeToString(sig)); !errors.Is(err, ErrNonceExpired) {
		t.Fatalf("expected ErrNonceExpired, got %v", err)
	}
}

func TestVerifyTokenRejectsTamperedToken(t *testing.T) {
	key, _ := crypto.GenerateKey()
	addr := crypto.PubkeyToAddress(key.PublicKey).Hex()
	svc := NewAuthService("secret-a", time.Hour)

	_, message, _, _ := svc.Challenge(addr)
	sig, _ := crypto.Sign(accounts.TextHash([]byte(message)), key)
	token, _, err := svc.Login(addr, "0x"+hex.EncodeToString(sig))
	if err != nil {
		t.Fatalf("login: %v", err)
	}

	other := NewAuthService("secret-b", time.Hour)
	if _, err := other.VerifyToken(token); !errors.Is(err, ErrInvalidToken) {
		t.Fatalf("expected ErrInvalidToken for wrong secret, got %v", err)
	}
	if _, err := svc.VerifyToken(token + "x"); !errors.Is(err, ErrInvalidToken) {
		t.Fatalf("expected ErrInvalidToken for tampered token, got %v", err)
	}
}
