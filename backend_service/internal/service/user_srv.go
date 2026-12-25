package service

import (
	"errors"
	"fmt"
	"sort"
	"strings"
	"sync"
	"time"

	"backend_service/internal/model"
	"backend_service/internal/types"
)

var (
	ErrUserNotFound = errors.New("user not found")
	ErrInvalidInput = errors.New("invalid input")
	ErrEmailExists  = errors.New("email already exists")
)

// UserService is an in-memory user store. It is a deliberate placeholder for
// the PostgreSQL-backed repository described in the design docs; the HTTP
// layer only depends on this service API, so the storage can be swapped later.
type UserService struct {
	mu    sync.RWMutex
	users map[string]*model.User
	seq   uint64
	now   func() time.Time
}

// NewUserService creates an empty user service.
func NewUserService() *UserService {
	return &UserService{
		users: make(map[string]*model.User),
		now:   time.Now,
	}
}

// Create stores a new user, rejecting duplicate emails.
func (s *UserService) Create(req types.CreateUserRequest) (*model.User, error) {
	name := strings.TrimSpace(req.Name)
	email := normalizeEmail(req.Email)
	if name == "" || email == "" {
		return nil, ErrInvalidInput
	}

	s.mu.Lock()
	defer s.mu.Unlock()

	if s.emailTaken(email, "") {
		return nil, ErrEmailExists
	}

	s.seq++
	now := s.now().UTC()
	user := &model.User{
		ID:        fmt.Sprintf("u_%06d", s.seq),
		Name:      name,
		Email:     email,
		CreatedAt: now,
		UpdatedAt: now,
	}
	s.users[user.ID] = user
	cp := *user
	return &cp, nil
}

// Get returns a user by ID.
func (s *UserService) Get(id string) (*model.User, error) {
	s.mu.RLock()
	defer s.mu.RUnlock()

	user, ok := s.users[id]
	if !ok {
		return nil, ErrUserNotFound
	}
	cp := *user
	return &cp, nil
}

// Update applies a partial update to an existing user.
func (s *UserService) Update(id string, req types.UpdateUserRequest) (*model.User, error) {
	name := strings.TrimSpace(req.Name)
	email := normalizeEmail(req.Email)

	s.mu.Lock()
	defer s.mu.Unlock()

	user, ok := s.users[id]
	if !ok {
		return nil, ErrUserNotFound
	}
	if email != "" && s.emailTaken(email, id) {
		return nil, ErrEmailExists
	}
	if name != "" {
		user.Name = name
	}
	if email != "" {
		user.Email = email
	}
	user.UpdatedAt = s.now().UTC()

	cp := *user
	return &cp, nil
}

// Delete removes a user by ID.
func (s *UserService) Delete(id string) error {
	s.mu.Lock()
	defer s.mu.Unlock()

	if _, ok := s.users[id]; !ok {
		return ErrUserNotFound
	}
	delete(s.users, id)
	return nil
}

// List returns all users ordered by ID.
func (s *UserService) List() []model.User {
	s.mu.RLock()
	defer s.mu.RUnlock()

	ids := make([]string, 0, len(s.users))
	for id := range s.users {
		ids = append(ids, id)
	}
	sort.Strings(ids)

	out := make([]model.User, 0, len(ids))
	for _, id := range ids {
		out = append(out, *s.users[id])
	}
	return out
}

// emailTaken must be called with s.mu held.
func (s *UserService) emailTaken(email, excludeID string) bool {
	for id, user := range s.users {
		if id != excludeID && user.Email == email {
			return true
		}
	}
	return false
}

func normalizeEmail(email string) string {
	return strings.ToLower(strings.TrimSpace(email))
}
