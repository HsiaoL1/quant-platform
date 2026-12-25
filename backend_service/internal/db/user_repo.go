package db

import (
	"context"
	"database/sql"
	"errors"

	"github.com/lib/pq"

	"backend_service/internal/model"
	"backend_service/internal/repository"
)

// PostgresUserRepository is a PostgreSQL-backed UserRepository.
type PostgresUserRepository struct {
	pool *sql.DB
}

// NewPostgresUserRepository creates a repository using the given pool.
func NewPostgresUserRepository(pool *sql.DB) *PostgresUserRepository {
	return &PostgresUserRepository{pool: pool}
}

func (r *PostgresUserRepository) Create(ctx context.Context, user *model.User) error {
	_, err := r.pool.ExecContext(ctx, `
		INSERT INTO users (id, name, email, wallet_address, created_at, updated_at)
		VALUES ($1, $2, $3, $4, $5, $6)`,
		user.ID, user.Name, user.Email, user.WalletAddress, user.CreatedAt, user.UpdatedAt,
	)
	if err != nil {
		if isUniqueViolation(err) {
			return repository.ErrEmailTaken
		}
		return err
	}
	return nil
}

func (r *PostgresUserRepository) Get(ctx context.Context, id string) (*model.User, error) {
	var user model.User
	err := r.pool.QueryRowContext(ctx, `
		SELECT id, name, email, wallet_address, created_at, updated_at
		FROM users WHERE id = $1`, id,
	).Scan(&user.ID, &user.Name, &user.Email, &user.WalletAddress, &user.CreatedAt, &user.UpdatedAt)
	if err != nil {
		if errors.Is(err, sql.ErrNoRows) {
			return nil, repository.ErrNotFound
		}
		return nil, err
	}
	return &user, nil
}

func (r *PostgresUserRepository) Update(ctx context.Context, user *model.User) error {
	res, err := r.pool.ExecContext(ctx, `
		UPDATE users SET name = $1, email = $2, updated_at = $3
		WHERE id = $4`,
		user.Name, user.Email, user.UpdatedAt, user.ID,
	)
	if err != nil {
		if isUniqueViolation(err) {
			return repository.ErrEmailTaken
		}
		return err
	}
	affected, err := res.RowsAffected()
	if err != nil {
		return err
	}
	if affected == 0 {
		return repository.ErrNotFound
	}
	return nil
}

func (r *PostgresUserRepository) Delete(ctx context.Context, id string) error {
	res, err := r.pool.ExecContext(ctx, `DELETE FROM users WHERE id = $1`, id)
	if err != nil {
		return err
	}
	affected, err := res.RowsAffected()
	if err != nil {
		return err
	}
	if affected == 0 {
		return repository.ErrNotFound
	}
	return nil
}

func (r *PostgresUserRepository) ListByWallet(ctx context.Context, walletAddress string) ([]model.User, error) {
	rows, err := r.pool.QueryContext(ctx, `
		SELECT id, name, email, wallet_address, created_at, updated_at
		FROM users WHERE wallet_address = $1 ORDER BY id`, walletAddress)
	if err != nil {
		return nil, err
	}
	defer rows.Close()

	users := make([]model.User, 0)
	for rows.Next() {
		var user model.User
		if err := rows.Scan(&user.ID, &user.Name, &user.Email, &user.WalletAddress, &user.CreatedAt, &user.UpdatedAt); err != nil {
			return nil, err
		}
		users = append(users, user)
	}
	if err := rows.Err(); err != nil {
		return nil, err
	}
	return users, nil
}

func (r *PostgresUserRepository) EmailExists(ctx context.Context, email, excludeID string) (bool, error) {
	var exists bool
	err := r.pool.QueryRowContext(ctx, `
		SELECT EXISTS(
			SELECT 1 FROM users WHERE email = $1 AND id <> $2
		)`, email, excludeID,
	).Scan(&exists)
	if err != nil {
		return false, err
	}
	return exists, nil
}

func isUniqueViolation(err error) bool {
	var pqErr *pq.Error
	return errors.As(err, &pqErr) && pqErr.Code == "23505"
}
