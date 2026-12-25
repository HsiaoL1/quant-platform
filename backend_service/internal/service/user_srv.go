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
)

// UserService implements user management use-cases on top of a UserRepository.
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

// Create validates input and persists a new user.
func (s *UserService) Create(ctx context.Context, req types.CreateUserRequest) (*model.User, error) {
	name := strings.TrimSpace(req.Name)
	email := normalizeEmail(req.Email)
	if name == "" || email == "" {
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
		ID:        s.idGen(),
		Name:      name,
		Email:     email,
		CreatedAt: now,
		UpdatedAt: now,
	}
	if err := s.repo.Create(ctx, user); err != nil {
		return nil, err
	}
	return user, nil
}

// Get returns a user by ID.
func (s *UserService) Get(ctx context.Context, id string) (*model.User, error) {
	return s.repo.Get(ctx, id)
}

// Update applies a partial update to an existing user.
func (s *UserService) Update(ctx context.Context, id string, req types.UpdateUserRequest) (*model.User, error) {
	name := strings.TrimSpace(req.Name)
	email := normalizeEmail(req.Email)

	user, err := s.repo.Get(ctx, id)
	if err != nil {
		return nil, err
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

// Delete removes a user by ID.
func (s *UserService) Delete(ctx context.Context, id string) error {
	return s.repo.Delete(ctx, id)
}

// List returns all users ordered by ID.
func (s *UserService) List(ctx context.Context) ([]model.User, error) {
	return s.repo.List(ctx)
}

func normalizeEmail(email string) string {
	return strings.ToLower(strings.TrimSpace(email))
}

func newUserID() string {
	b := make([]byte, 8)
	if _, err := rand.Read(b); err != nil {
		return fmt.Sprintf("u_%d", time.Now().UnixNano())
	}
	return "u_" + hex.EncodeToString(b)
}
