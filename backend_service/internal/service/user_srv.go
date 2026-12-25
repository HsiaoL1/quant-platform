package service

import (
	"context"
	"crypto/rand"
	"encoding/hex"
	"errors"
	"fmt"
	"strings"
	"time"

	"backend_service/internal/model"
	"backend_service/internal/repository"
	"backend_service/internal/types"
)

var (
	ErrUserNotFound = repository.ErrNotFound
	ErrEmailExists  = repository.ErrEmailTaken
	ErrInvalidInput = errors.New("invalid input")
	ErrForbidden    = errors.New("forbidden")
)

// UserService implements user management use-cases on top of a UserRepository.
// Every operation is scoped to the authenticated wallet address.
type UserService struct {
	repo  repository.UserRepository
	now   func() time.Time
	idGen func() string
}

// NewUserService creates a service backed by repo. If repo is nil an in-memory
// repository is used (useful for tests and local development).
func NewUserService(repo repository.UserRepository) *UserService {
	if repo == nil {
		repo = repository.NewMemoryUserRepository()
	}
	return &UserService{
		repo:  repo,
		now:   time.Now,
		idGen: newUserID,
	}
}

// Create validates input and persists a new user owned by wallet.
func (s *UserService) Create(ctx context.Context, wallet string, req types.CreateUserRequest) (*model.User, error) {
	owner := normalizeWallet(wallet)
	name := strings.TrimSpace(req.Name)
	email := normalizeEmail(req.Email)
	if owner == "" || name == "" || email == "" {
		return nil, ErrInvalidInput
	}

	exists, err := s.repo.EmailExists(ctx, email, "")
	if err != nil {
		return nil, err
	}
	if exists {
		return nil, ErrEmailExists
	}

	now := s.now().UTC()
	user := &model.User{
		ID:            s.idGen(),
		Name:          name,
		Email:         email,
		WalletAddress: owner,
		CreatedAt:     now,
		UpdatedAt:     now,
	}
	if err := s.repo.Create(ctx, user); err != nil {
		return nil, err
	}
	return user, nil
}

// Get returns a user by ID if it belongs to wallet.
func (s *UserService) Get(ctx context.Context, id, wallet string) (*model.User, error) {
	user, err := s.repo.Get(ctx, id)
	if err != nil {
		return nil, err
	}
	owner := normalizeWallet(wallet)
	if owner == "" || user.WalletAddress != owner {
		return nil, ErrForbidden
	}
	return user, nil
}

// Update applies a partial update to a user owned by wallet.
func (s *UserService) Update(ctx context.Context, id, wallet string, req types.UpdateUserRequest) (*model.User, error) {
	owner := normalizeWallet(wallet)
	name := strings.TrimSpace(req.Name)
	email := normalizeEmail(req.Email)

	user, err := s.repo.Get(ctx, id)
	if err != nil {
		return nil, err
	}
	if owner == "" || user.WalletAddress != owner {
		return nil, ErrForbidden
	}

	if email != "" && email != user.Email {
		exists, err := s.repo.EmailExists(ctx, email, id)
		if err != nil {
			return nil, err
		}
		if exists {
			return nil, ErrEmailExists
		}
		user.Email = email
	}
	if name != "" {
		user.Name = name
	}
	user.UpdatedAt = s.now().UTC()

	if err := s.repo.Update(ctx, user); err != nil {
		return nil, err
	}
	return user, nil
}

// Delete removes a user by ID if it belongs to wallet.
func (s *UserService) Delete(ctx context.Context, id, wallet string) error {
	owner := normalizeWallet(wallet)
	user, err := s.repo.Get(ctx, id)
	if err != nil {
		return err
	}
	if owner == "" || user.WalletAddress != owner {
		return ErrForbidden
	}
	return s.repo.Delete(ctx, id)
}

// List returns all users owned by wallet, ordered by ID.
func (s *UserService) List(ctx context.Context, wallet string) ([]model.User, error) {
	owner := normalizeWallet(wallet)
	if owner == "" {
		return nil, ErrInvalidInput
	}
	return s.repo.ListByWallet(ctx, owner)
}

func normalizeEmail(email string) string {
	return strings.ToLower(strings.TrimSpace(email))
}

func normalizeWallet(wallet string) string {
	return strings.ToLower(strings.TrimSpace(wallet))
}

func newUserID() string {
	b := make([]byte, 8)
	if _, err := rand.Read(b); err != nil {
		return fmt.Sprintf("u_%d", time.Now().UnixNano())
	}
	return "u_" + hex.EncodeToString(b)
}
