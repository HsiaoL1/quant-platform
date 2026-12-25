package main

import (
	"context"
	"errors"
	"log"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"backend_service/config"
	"backend_service/internal/auth"
	dbpkg "backend_service/internal/db"
	"backend_service/internal/handlers"
	"backend_service/internal/repository"
	"backend_service/internal/router"
	"backend_service/internal/service"
)

const tokenTTL = 24 * time.Hour

func main() {
	cfg := config.Load()

	if cfg.JWTSecret == config.DefaultJWTSecret {
		log.Println("WARNING: JWT_SECRET not set; using insecure development secret")
	}
	if cfg.QuantEngineURL == "" {
		log.Println("QUANT_ENGINE_URL not set; /api/v1/backtests is disabled (503)")
	}

	repo, cleanup, err := buildUserRepository(cfg)
	if err != nil {
		log.Fatalf("repository setup failed: %v", err)
	}
	defer cleanup()

	userSvc := service.NewUserService(repo)
	authSvc := auth.NewAuthService(cfg.JWTSecret, tokenTTL)
	backtestHandler := handlers.NewBacktestHandler(cfg.QuantEngineURL)
	engine := router.SetupRoutes(userSvc, authSvc, backtestHandler)

	srv := &http.Server{
		Addr:              cfg.Addr,
		Handler:           engine,
		ReadHeaderTimeout: 5 * time.Second,
	}

	go func() {
		log.Printf("api server listening on %s (env=%s)", cfg.Addr, cfg.Env)
		if err := srv.ListenAndServe(); err != nil && !errors.Is(err, http.ErrServerClosed) {
			log.Fatalf("server failed: %v", err)
		}
	}()

	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	<-quit

	log.Println("shutting down api server...")
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := srv.Shutdown(ctx); err != nil {
		log.Printf("graceful shutdown error: %v", err)
	}
}

func buildUserRepository(cfg config.Config) (repository.UserRepository, func(), error) {
	if cfg.DatabaseURL == "" {
		log.Println("DATABASE_URL not set; using in-memory user repository (data is not persisted)")
		return repository.NewMemoryUserRepository(), func() {}, nil
	}

	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	pool, err := dbpkg.Open(ctx, cfg.DatabaseURL)
	if err != nil {
		return nil, nil, err
	}
	if err := dbpkg.Migrate(ctx, pool); err != nil {
		_ = pool.Close()
		return nil, nil, err
	}

	log.Println("using PostgreSQL user repository")
	return dbpkg.NewPostgresUserRepository(pool), func() { _ = pool.Close() }, nil
}
