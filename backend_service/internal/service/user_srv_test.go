package service

import (
	"context"
	"errors"
	"strings"
	"testing"

	"backend_service/internal/repository"
	"backend_service/internal/types"
)

const (
	walletA = "0xaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
	walletB = "0xbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
)

func TestUserServiceCRUD(t *testing.T) {
	svc := NewUserService(repository.NewMemoryUserRepository())
	ctx := context.Background()

	created, err := svc.Create(ctx, strings.ToUpper(walletA), types.CreateUserRequest{Name: " Alice ", Email: "Alice@Example.com"})
	if err != nil {
		t.Fatalf("create: %v", err)
	}
	if !strings.HasPrefix(created.ID, "u_") || created.Name != "Alice" || created.Email != "alice@example.com" {
		t.Fatalf("unexpected user: %+v", created)
	}
	if created.WalletAddress != walletA {
		t.Fatalf("expected wallet %s, got %s", walletA, created.WalletAddress)
	}

	got, err := svc.Get(ctx, created.ID, walletA)
	if err != nil || got.Email != "alice@example.com" {
		t.Fatalf("get: %+v, %v", got, err)
	}

	updated, err := svc.Update(ctx, created.ID, walletA, types.UpdateUserRequest{Name: "Bob"})
	if err != nil || updated.Name != "Bob" || updated.Email != "alice@example.com" {
		t.Fatalf("update: %+v, %v", updated, err)
	}

	list, err := svc.List(ctx, walletA)
	if err != nil || len(list) != 1 || list[0].ID != created.ID {
		t.Fatalf("list: %+v, %v", list, err)
	}

	if err := svc.Delete(ctx, created.ID, walletA); err != nil {
		t.Fatalf("delete: %v", err)
	}
	if _, err := svc.Get(ctx, created.ID, walletA); !errors.Is(err, ErrUserNotFound) {
		t.Fatalf("expected ErrUserNotFound, got %v", err)
	}
}

func TestUserServiceOwnership(t *testing.T) {
	svc := NewUserService(repository.NewMemoryUserRepository())
	ctx := context.Background()

	owned, err := svc.Create(ctx, walletA, types.CreateUserRequest{Name: "Alice", Email: "alice@example.com"})
	if err != nil {
		t.Fatalf("create: %v", err)
	}

	// Another wallet cannot read, update, delete or list someone else's user
	if _, err := svc.Get(ctx, owned.ID, walletB); !errors.Is(err, ErrForbidden) {
		t.Fatalf("expected ErrForbidden on get, got %v", err)
	}
	if _, err := svc.Update(ctx, owned.ID, walletB, types.UpdateUserRequest{Name: "Hacked"}); !errors.Is(err, ErrForbidden) {
		t.Fatalf("expected ErrForbidden on update, got %v", err)
	}
	if err := svc.Delete(ctx, owned.ID, walletB); !errors.Is(err, ErrForbidden) {
		t.Fatalf("expected ErrForbidden on delete, got %v", err)
	}
	list, err := svc.List(ctx, walletB)
	if err != nil || len(list) != 0 {
		t.Fatalf("expected empty list for other wallet, got %+v, %v", list, err)
	}

	// Empty wallet is rejected
	if _, err := svc.Create(ctx, "", types.CreateUserRequest{Name: "X", Email: "x@example.com"}); !errors.Is(err, ErrInvalidInput) {
		t.Fatalf("expected ErrInvalidInput for empty wallet, got %v", err)
	}
}

func TestUserServiceValidation(t *testing.T) {
	svc := NewUserService(repository.NewMemoryUserRepository())
	ctx := context.Background()

	if _, err := svc.Create(ctx, walletA, types.CreateUserRequest{Name: "A"}); !errors.Is(err, ErrInvalidInput) {
		t.Fatalf("expected ErrInvalidInput for missing email, got %v", err)
	}

	first, err := svc.Create(ctx, walletA, types.CreateUserRequest{Name: "A", Email: "a@example.com"})
	if err != nil {
		t.Fatalf("create first: %v", err)
	}
	second, err := svc.Create(ctx, walletA, types.CreateUserRequest{Name: "B", Email: "b@example.com"})
	if err != nil {
		t.Fatalf("create second: %v", err)
	}

	if _, err := svc.Create(ctx, walletA, types.CreateUserRequest{Name: "C", Email: "a@example.com"}); !errors.Is(err, ErrEmailExists) {
		t.Fatalf("expected ErrEmailExists on duplicate create, got %v", err)
	}
	if _, err := svc.Update(ctx, second.ID, walletA, types.UpdateUserRequest{Email: "a@example.com"}); !errors.Is(err, ErrEmailExists) {
		t.Fatalf("expected ErrEmailExists on duplicate update, got %v", err)
	}
	if _, err := svc.Update(ctx, second.ID, walletA, types.UpdateUserRequest{Email: "b@example.com"}); err != nil {
		t.Fatalf("self email update should succeed: %v", err)
	}
	if _, err := svc.Update(ctx, first.ID, walletA, types.UpdateUserRequest{Name: "X"}); err != nil {
		t.Fatalf("update first: %v", err)
	}
	if err := svc.Delete(ctx, "missing", walletA); !errors.Is(err, ErrUserNotFound) {
		t.Fatalf("expected ErrUserNotFound, got %v", err)
	}
}
