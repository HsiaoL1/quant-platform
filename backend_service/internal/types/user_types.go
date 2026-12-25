package types

// CreateUserRequest is the payload for POST /api/v1/users.
type CreateUserRequest struct {
	Name  string `json:"name" binding:"required,min=1,max=100"`
	Email string `json:"email" binding:"required,email"`
}

// UpdateUserRequest is the payload for PUT /api/v1/users/:id.
type UpdateUserRequest struct {
	Name  string `json:"name" binding:"omitempty,min=1,max=100"`
	Email string `json:"email" binding:"omitempty,email"`
}

// ErrorResponse is the uniform error envelope returned by the API.
type ErrorResponse struct {
	Error string `json:"error"`
}
