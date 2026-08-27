# API Design — Server

## Base URL
`http://localhost:8000`

## Authentication
All protected routes require a Bearer token in the `Authorization` header.

```
Authorization: Bearer <access_token>
```

Obtain a token via `POST /api/auth/login`.

---

## Endpoints

### Auth
| Method | Path             | Description        |
|--------|------------------|--------------------|
| POST   | /api/auth/login  | Login, get JWT     |

### Users
| Method | Path               | Description          |
|--------|--------------------|----------------------|
| GET    | /api/users/        | List all users       |
| GET    | /api/users/{id}    | Get user by ID       |
| POST   | /api/users/        | Create a new user    |
| PUT    | /api/users/{id}    | Update a user        |
| DELETE | /api/users/{id}    | Delete a user        |

### Orders
| Method | Path               | Description          |
|--------|--------------------|----------------------|
| GET    | /api/orders/       | List all orders      |
| GET    | /api/orders/{id}   | Get order by ID      |
| POST   | /api/orders/       | Create a new order   |
| DELETE | /api/orders/{id}   | Delete an order      |

### Health
| Method | Path     | Description           |
|--------|----------|-----------------------|
| GET    | /health  | Service health check  |

---

## Error Responses

| Status | Meaning                  |
|--------|--------------------------|
| 400    | Bad request / validation |
| 401    | Unauthorised             |
| 404    | Resource not found       |
| 422    | Unprocessable entity     |
| 500    | Internal server error    |
