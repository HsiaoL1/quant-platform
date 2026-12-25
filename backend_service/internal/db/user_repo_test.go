package db

import (
	"context"
	"errors"
	"os"
	"testing"
	"time"

	"backend_service/internal/model"
	"backend_service/internal/repository"
)

const (
	testWalletA = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
	testWalletB = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
)

func TestPostgresUserRepository(t *testing.T) {
	dsn := os.Getenv("TEST_DATABASE_URL")
	if dsn == "" {
		t.Skip("TEST_DATABASE_URL not set; skipping PostgreSQL integration test")
	}

	ctx := context.Background()
	pool, err := Open(ctx, dsn)
	if err != nil {
		t.Fatalf("open: %v", err)
	}
	defer pool.Close()

	if err := Migrate(ctx, pool); err != nil {
		t.Fatalf("migrate: %v", err)
	}
	if _, err := pool.ExecContext(ctx, `DELETE FROM users`); err != nil {
		t.Fatalf("cleanup: %v", err)
	}

	repo := NewPostgresUserRepository(pool)
	now := time.Now().UTC().Truncate(time.Microsecond)

	alice := &model.User{ID: "u_alice", Name: "Alice", Email: "alice@example.com", WalletAddress: testWalletA, CreatedAt: now, UpdatedAt: now}
	if err := repo.Create(ctx, alice); err != nil {
		t.Fatalf("create: %v", err)
	}

	duplicate := &model.User{ID: "u_other", Name: "Other", Email: "alice@example.com", WalletAddress: testWalletB, CreatedAt: now, UpdatedAt: now}
	if err := repo.Create(ctx, duplicate); !errors.Is(err, repository.ErrEmailTaken) {
		t.Fatalf("expected ErrEmailTaken on duplicate create, got %v", err)
	}

	got, err := repo.Get(ctx, alice.ID)
	if err != nil || got.Name != "Alice" || got.Email != "alice@example.com" || got.WalletAddress != testWalletA {
		t.Fatalf("get: %+v, %v", got, err)
	}

	exists, err := repo.EmailExists(ctx, "alice@example.com", "u_other")
	if err != nil || !exists {
		t.Fatalf("email exists: %v, %v", exists, err)
	}
	exists, err = repo.EmailExists(ctx, "alice@example.com", alice.ID)
	if err != nil || exists {
		t.Fatalf("email exists self-exclusion: %v, %v", exists, err)
	}

	got.Name = "Alice Updated"
	got.Email = "alice2@example.com"
	got.UpdatedAt = now.Add(time.Minute)
	if err := repo.Update(ctx, got); err != nil {
		t.Fatalf("update: %v", err)
	}

	bob := &model.User{ID: "u_bob", Name: "Bob", Email: "bob@example.com", WalletAddress: testWalletB, CreatedAt: now, UpdatedAt: now}
	if err := repo.Create(ctx, bob); err != nil {
		t.Fatalf("create bob: %v", err)
	}
	bob.Email = "alice2@example.com"
	if err := repo.Update(ctx, bob); !errors.Is(err, repository.ErrEmailTaken) {
		t.Fatalf("expected ErrEmailTaken on duplicate update, got %v", err)
	}

	listA, err := repo.ListByWallet(ctx, testWalletA)
	if err != nil || len(listA) != 1 || listA[0].ID != "u_alice" || listA[0].Email != "alice2@example.com" {
		t.Fatalf("list A: %+v, %v", listA, err)
	}
	listB, err := repo.ListByWallet(ctx, testWalletB)
	if err != nil || len(listB) != 1 || listB[0].ID != "u_bob" {
		t.Fatalf("list B: %+v, %v", listB, err)
	}

	if err := repo.Delete(ctx, alice.ID); err != nil {
		t.Fatalf("delete: %v", err)
	}
	if _, err := repo.Get(ctx, alice.ID); !errors.Is(err, repository.ErrNotFound) {
		t.Fatalf("expected ErrNotFound after delete, got %v", err)
	}
	if err := repo.Delete(ctx, alice.ID); !errors.Is(err, repository.ErrNotFound) {
		t.Fatalf("expected ErrNotFound on second delete, got %v", err)
	}
}
