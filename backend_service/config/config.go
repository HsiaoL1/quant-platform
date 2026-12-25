package config

import (
	"os"
	"strings"
)

// DefaultJWTSecret is used only when JWT_SECRET is not configured.
const DefaultJWTSecret = "insecure-dev-secret-change-me"

// Config holds runtime configuration loaded from environment variables.
type Config struct {
	Addr           string
	Env            string
	DatabaseURL    string
	JWTSecret      string
	QuantEngineURL string
}

// Load reads configuration from the environment with safe defaults.
func Load() Config {
	addr := strings.TrimSpace(os.Getenv("PORT"))
	if addr == "" {
		addr = "8080"
	}
	if !strings.Contains(addr, ":") {
		addr = ":" + addr
	}

	env := strings.TrimSpace(os.Getenv("APP_ENV"))
	if env == "" {
		env = "development"
	}

	secret := strings.TrimSpace(os.Getenv("JWT_SECRET"))
	if secret == "" {
		secret = DefaultJWTSecret
	}

	return Config{
		Addr:           addr,
		Env:            env,
		DatabaseURL:    strings.TrimSpace(os.Getenv("DATABASE_URL")),
		JWTSecret:      secret,
		QuantEngineURL: strings.TrimSpace(os.Getenv("QUANT_ENGINE_URL")),
	}
}
