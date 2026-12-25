package repository

import (
	"context"
	"sort"
	"sync"

	"backend_service/internal/model"
)

// MemoryUserRepository is a concurrency-safe in-memory UserRepository, used
// for tests and as a fallback when DATABASE_URL is not configured.
type MemoryUserRepository struct {
	mu    sync.RWMutex
	users map[string]model.User
}

// NewMemoryUserRepository creates an empty in-memory repository.
func NewMemoryUserRepository() *MemoryUserRepository {
	return &MemoryUserRepository{users: make(map[string]model.User)}
}

func (r *MemoryUserRepository) Create(_ context.Context, user *model.User) error {
	r.mu.Lock()
	defer r.mu.Unlock()

	if r.emailExistsLocked(user.Email, "") {
		return ErrEmailTaken
	}
	r.users[user.ID] = *user
	return nil
}

func (r *MemoryUserRepository) Get(_ context.Context, id string) (*model.User, error) {
	r.mu.RLock()
	defer r.mu.RUnlock()

	user, ok := r.users[id]
	if !ok {
		return nil, ErrNotFound
	}
	cp := user
	return &cp, nil
}

func (r *MemoryUserRepository) Update(_ context.Context, user *model.User) error {
	r.mu.Lock()
	defer r.mu.Unlock()

	if _, ok := r.users[user.ID]; !ok {
		return ErrNotFound
	}
	if r.emailExistsLocked(user.Email, user.ID) {
		return ErrEmailTaken
	}
	r.users[user.ID] = *user
	return nil
}

func (r *MemoryUserRepository) Delete(_ context.Context, id string) error {
	r.mu.Lock()
	defer r.mu.Unlock()

	if _, ok := r.users[id]; !ok {
		return ErrNotFound
	}
	delete(r.users, id)
	return nil
}

func (r *MemoryUserRepository) ListByWallet(_ context.Context, walletAddress string) ([]model.User, error) {
	r.mu.RLock()
	defer r.mu.RUnlock()

	ids := make([]string, 0)
	for id, user := range r.users {
		if user.WalletAddress == walletAddress {
			ids = append(ids, id)
		}
	}
	sort.Strings(ids)

	out := make([]model.User, 0, len(ids))
	for _, id := range ids {
		out = append(out, r.users[id])
	}
	return out, nil
}

func (r *MemoryUserRepository) EmailExists(_ context.Context, email, excludeID string) (bool, error) {
	r.mu.RLock()
	defer r.mu.RUnlock()
	return r.emailExistsLocked(email, excludeID), nil
}

func (r *MemoryUserRepository) emailExistsLocked(email, excludeID string) bool {
	for id, user := range r.users {
		if id != excludeID && user.Email == email {
			return true
		}
	}
	return false
}
