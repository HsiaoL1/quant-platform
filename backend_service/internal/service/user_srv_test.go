package service

import (
	"context"
	"errors"
	"strings"
	"testing"

	"backend_service/internal/repository"
	"backend_service/internal/types"
)

func TestUserServiceCRUD(t *testing.T) {
	svc := NewUserService(repository.NewMemoryUserRepository())
	ctx := context.Background()

	created, err := svc.Create(ctx, types.CreateUserRequest{Name: " Alice ", Email: "Alice@Example.com"})
	if err != nil {
		t.Fatalf("create: %v", err)
	}
	if !strings.HasPrefix(created.ID, "u_") || created.Name != "Alice" || created.Email != "alice@example.com" {
		t.Fatalf("unexpected user: %+v", created)
	}

	got, err := svc.Get(ctx, created.ID)
	if err != nil || got.Email != "alice@example.com" {
		t.Fatalf("get: %+v, %v", got, err)
	}

	updated, err := svc.Update(ctx, created.ID, types.UpdateUserRequest{Name: "Bob"})
	if err != nil || updated.Name != "Bob" || updated.Email != "alice@example.com" {
		t.Fatalf("update: %+v, %v", updated, err)
	}

	list, err := svc.List(ctx)
	if err != nil || len(list) != 1 || list[0].ID != created.ID {
		t.Fatalf("list: %+v, %v", list, err)
	}

	if err := svc.Delete(ctx, created.ID); err != nil {
		t.Fatalf("delete: %v", err)
	}
	if _, err := svc.Get(ctx, created.ID); !errors.Is(err, ErrUserNotFound) {
		t.Fatalf("expected ErrUserNotFound, got %v", err)
	}
}

func TestUserServiceValidation(t *testing.T) {
	svc := NewUserService(repository.NewMemoryUserRepository())
	ctx := context.Background()

	if _, err := svc.Create(ctx, types.CreateUserRequest{Name: "A"}); !errors.Is(err, ErrInvalidInput) {
		t.Fatalf("expected ErrInvalidInput for missing email, got %v", err)
	}

	first, err := svc.Create(ctx, types.CreateUserRequest{Name: "A", Email: "a@example.com"})
	if err != nil {
		t.Fatalf("create first: %v", err)
	}
	second, err := svc.Create(ctx, types.CreateUserRequest{Name: "B", Email: "b@example.com"})
	if err != nil {
		t.Fatalf("create second: %v", err)
	}

	if _, err := svc.Create(ctx, types.CreateUserRequest{Name: "C", Email: "a@example.com"}); !errors.Is(err, ErrEmailExists) {
		t.Fatalf("expected ErrEmailExists on duplicate create, got %v", err)
	}
	if _, err := svc.Update(ctx, second.ID, types.UpdateUserRequest{Email: "a@example.com"}); !errors.Is(err, ErrEmailExists) {
		t.Fatalf("expected ErrEmailExists on duplicate update, got %v", err)
	}
	if _, err := svc.Update(ctx, second.ID, types.UpdateUserRequest{Email: "b@example.com"}); err != nil {
		t.Fatalf("self email update should succeed: %v", err)
	}
	if _, err := svc.Update(ctx, first.ID, types.UpdateUserRequest{Name: "X"}); err != nil {
		t.Fatalf("update first: %v", err)
	}
	if err := svc.Delete(ctx, "missing"); !errors.Is(err, ErrUserNotFound) {
		t.Fatalf("expected ErrUserNotFound, got %v", err)
	}
}
