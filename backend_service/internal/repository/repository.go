package repository

import (
	"context"
	"errors"

	"backend_service/internal/model"
)

var (
	// ErrNotFound is returned when a user does not exist.
	ErrNotFound = errors.New("user not found")
	// ErrEmailTaken is returned when a unique email constraint is violated.
	ErrEmailTaken = errors.New("email already exists")
)

// UserRepository is the persistence contract for users.
type UserRepository interface {
	Create(ctx context.Context, user *model.User) error
	Get(ctx context.Context, id string) (*model.User, error)
	Update(ctx context.Context, user *model.User) error
	Delete(ctx context.Context, id string) error
	ListByWallet(ctx context.Context, walletAddress string) ([]model.User, error)
	EmailExists(ctx context.Context, email, excludeID string) (bool, error)
}
