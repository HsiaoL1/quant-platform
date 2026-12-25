package service

import (
	"errors"
	"testing"

	"backend_service/internal/types"
)

func TestUserServiceCRUD(t *testing.T) {
	svc := NewUserService()

	created, err := svc.Create(types.CreateUserRequest{Name: " Alice ", Email: "Alice@Example.com"})
	if err != nil {
		t.Fatalf("create: %v", err)
	}
	if created.ID != "u_000001" || created.Name != "Alice" || created.Email != "alice@example.com" {
		t.Fatalf("unexpected user: %+v", created)
	}

	got, err := svc.Get(created.ID)
	if err != nil || got.Email != "alice@example.com" {
		t.Fatalf("get: %+v, %v", got, err)
	}

	updated, err := svc.Update(created.ID, types.UpdateUserRequest{Name: "Bob"})
	if err != nil || updated.Name != "Bob" || updated.Email != "alice@example.com" {
		t.Fatalf("update: %+v, %v", updated, err)
	}

	list := svc.List()
	if len(list) != 1 || list[0].ID != created.ID {
		t.Fatalf("list: %+v", list)
	}

	if err := svc.Delete(created.ID); err != nil {
		t.Fatalf("delete: %v", err)
	}
	if _, err := svc.Get(created.ID); !errors.Is(err, ErrUserNotFound) {
		t.Fatalf("expected ErrUserNotFound, got %v", err)
	}
}

func TestUserServiceValidation(t *testing.T) {
	svc := NewUserService()

	if _, err := svc.Create(types.CreateUserRequest{Name: "A"}); !errors.Is(err, ErrInvalidInput) {
		t.Fatalf("expected ErrInvalidInput for missing email, got %v", err)
	}

	first, err := svc.Create(types.CreateUserRequest{Name: "A", Email: "a@example.com"})
	if err != nil {
		t.Fatalf("create first: %v", err)
	}
	second, err := svc.Create(types.CreateUserRequest{Name: "B", Email: "b@example.com"})
	if err != nil {
		t.Fatalf("create second: %v", err)
	}

	if _, err := svc.Create(types.CreateUserRequest{Name: "C", Email: "a@example.com"}); !errors.Is(err, ErrEmailExists) {
		t.Fatalf("expected ErrEmailExists on duplicate create, got %v", err)
	}
	if _, err := svc.Update(second.ID, types.UpdateUserRequest{Email: "a@example.com"}); !errors.Is(err, ErrEmailExists) {
		t.Fatalf("expected ErrEmailExists on duplicate update, got %v", err)
	}
	if _, err := svc.Update(second.ID, types.UpdateUserRequest{Email: "b@example.com"}); err != nil {
		t.Fatalf("self email update should succeed: %v", err)
	}
	if _, err := svc.Update(first.ID, types.UpdateUserRequest{Name: "X"}); err != nil {
		t.Fatalf("update first: %v", err)
	}
	if err := svc.Delete("missing"); !errors.Is(err, ErrUserNotFound) {
		t.Fatalf("expected ErrUserNotFound, got %v", err)
	}
}
