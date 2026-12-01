# FastAPI Backend Interview Questions

Use this file for verbal interview practice. Try answering each question in 60-120 seconds, then compare with the suggested answer.

Official references used while preparing this file:

- FastAPI docs: https://fastapi.tiangolo.com/
- Dependencies: https://fastapi.tiangolo.com/tutorial/dependencies/
- Testing: https://fastapi.tiangolo.com/tutorial/testing/
- Lifespan events: https://fastapi.tiangolo.com/advanced/events/
- Security: https://fastapi.tiangolo.com/tutorial/security/

## Core FastAPI

### 1. What is FastAPI?

FastAPI is a modern Python web framework for building APIs. It uses standard Python type hints, Starlette for the ASGI web layer, and Pydantic for data validation and serialization. It automatically generates OpenAPI documentation.

### 2. Why use FastAPI instead of Flask or Django?

FastAPI is a strong choice when you want typed request/response models, automatic validation, OpenAPI docs, async support, and a lightweight service-oriented framework. Flask is simpler and very flexible. Django is better when you want a full-stack framework with ORM, admin, auth, and batteries included.

### 3. What is ASGI, and why does it matter?

ASGI is the asynchronous server gateway interface used by modern Python web servers and frameworks. It supports HTTP, WebSockets, and async request handling. FastAPI apps usually run on ASGI servers such as Uvicorn or Hypercorn.

### 4. What happens when a request reaches a FastAPI endpoint?

FastAPI matches the route and method, parses path/query/header/cookie/body inputs, validates them through type hints and Pydantic models, resolves dependencies, calls the endpoint function, serializes the response, and returns an HTTP response.

### 5. What is the difference between `def` and `async def` endpoints?

Use `async def` when the endpoint awaits async I/O, such as an async database driver or async HTTP client. Use normal `def` for synchronous blocking code. Declaring `async def` but then calling blocking I/O inside it can hurt concurrency because it blocks the event loop.

## Routing And Validation

### 6. How do path parameters and query parameters differ?

Path parameters are part of the URL path and usually identify a resource, such as `/users/{user_id}`. Query parameters come after `?` and usually filter, paginate, or modify a request, such as `/users?active=true&limit=20`.

### 7. How does FastAPI validate request bodies?

Request bodies are commonly declared as Pydantic models. FastAPI parses JSON into the model, validates types and constraints, and returns a `422 Unprocessable Entity` response when validation fails.

### 8. What is a response model?

A response model defines the shape of the data returned by an endpoint. It improves documentation, filters unwanted fields, and validates/serializes the response.

### 9. Why might you use separate request and response models?

Inputs and outputs often have different fields. For example, a create-user request may contain a password, but the response must never include the password hash. Separate models also keep API contracts explicit.

### 10. What is `Annotated` used for in FastAPI?

`typing.Annotated` lets you attach FastAPI metadata to a type, such as `Query`, `Path`, `Header`, `Body`, or `Depends`, while keeping the base type clear.

## Pydantic

### 11. What role does Pydantic play in FastAPI?

Pydantic validates input data, converts compatible values, exposes structured error messages, and serializes models for responses. With Pydantic v2, `model_dump()` is commonly used to convert a model to a dict.

### 12. How do you add field constraints?

Use Pydantic `Field` or FastAPI parameter helpers such as `Query`, `Path`, and `Body`. Examples include minimum length, greater-than constraints, regex/pattern constraints, and default values.

### 13. What is the difference between validation and serialization?

Validation checks and converts incoming data into expected Python types. Serialization converts Python objects back into API-safe output such as JSON-compatible dicts and lists.

### 14. How do you hide sensitive fields from responses?

Use separate response models, configure serialization, and avoid returning raw ORM/domain objects that include sensitive fields. A user response model should omit password hashes, tokens, internal flags, and private metadata.

## Dependencies

### 15. What is FastAPI dependency injection?

Dependencies are callables declared with `Depends`. FastAPI resolves them before the endpoint runs. They can share common logic such as authentication, database sessions, pagination, feature flags, and authorization checks.

### 16. Why is dependency injection useful for testing?

FastAPI lets you override dependencies during tests. This allows tests to replace real databases, external services, or authentication logic with fakes.

### 17. How would you manage a database session per request?

Create a dependency that yields a session, then closes or rolls it back in a `finally` block. In production, use the pattern recommended by the database library and ensure sessions are not shared unsafely across requests.

### 18. What are dependency scopes?

Dependencies can run at different levels: endpoint-level, router-level, or app-level. Use broader scopes for cross-cutting concerns and endpoint-level dependencies for route-specific behavior.

## Errors And Middleware

### 19. How do you return a custom HTTP error?

Raise `HTTPException(status_code=..., detail=...)`. For broader behavior, register exception handlers.

### 20. What is middleware?

Middleware wraps request handling and can run code before and after a request. Common uses include request IDs, logging, metrics, CORS, timing, authentication hooks, and security headers.

### 21. How would you add request logging?

Use middleware to generate or propagate a request ID, log method/path/status/duration, and include useful context without logging secrets or large request bodies.

## Security

### 22. How do authentication and authorization differ?

Authentication identifies who the caller is. Authorization decides what the caller is allowed to do.

### 23. How would you implement JWT auth in FastAPI?

Use a security dependency to read the bearer token, verify signature/issuer/audience/expiry, load the user or claims, then enforce permissions in endpoint or service-layer dependencies.

### 24. What security risks should a FastAPI backend handle?

Validate input, enforce authentication and authorization, protect secrets, avoid leaking stack traces, configure CORS correctly, rate-limit sensitive endpoints, use HTTPS behind the load balancer, sanitize logs, and avoid returning sensitive fields.

## Database And Architecture

### 25. Should database access happen directly inside route functions?

For small prototypes it can, but production services are easier to test and maintain when route functions are thin and delegate business logic to service functions/classes.

### 26. How do you handle transactions?

Define clear transaction boundaries in the service layer or database dependency. Commit only after all related operations succeed. Roll back on failure. Avoid long transactions around slow external calls.

### 27. How would you structure a medium-sized FastAPI project?

Common structure: `main.py`, `routers/`, `schemas/`, `models/`, `services/`, `repositories/`, `dependencies/`, `config.py`, `tests/`. Keep API schemas separate from database models when the app grows.

### 28. What is the repository pattern?

It is a data-access abstraction that isolates persistence details from business logic. It can improve testability, but it may be unnecessary overhead for small apps.

## Testing

### 29. How do you test FastAPI endpoints?

Use `fastapi.testclient.TestClient` for synchronous tests. Make requests to the app, assert status codes, response bodies, headers, and dependency behavior.

### 30. How do dependency overrides work?

Set `app.dependency_overrides[dependency_func] = override_func` during a test, then clear overrides after the test. This is commonly used to mock auth or database sessions.

### 31. What should endpoint tests cover?

Happy path, validation errors, authentication failures, authorization failures, not-found cases, duplicate/conflict cases, pagination, filtering, and response shape.

## Performance And Operations

### 32. How do you scale a FastAPI service?

Run multiple worker processes behind a load balancer, keep endpoints stateless, use connection pooling, cache hot reads, push slow work to queues, tune database indexes, and instrument latency/error metrics.

### 33. What is the danger of blocking calls in async endpoints?

Blocking calls stop the event loop from serving other requests. Use async libraries, move blocking work to a thread/process pool, or make the endpoint synchronous.

### 34. How would you handle background work?

For lightweight best-effort tasks, FastAPI `BackgroundTasks` may be enough. For reliable production jobs, use a queue and worker system such as Celery, RQ, Dramatiq, Kafka consumers, or cloud queues.

### 35. What should a health check endpoint do?

A simple liveness endpoint can return whether the process is running. A readiness endpoint may check database connectivity, critical dependencies, and whether the app can safely receive traffic.

## System Design Prompts

### 36. Design a FastAPI service for file upload and processing.

Discuss upload limits, object storage, metadata database, virus scanning if relevant, background processing queue, idempotency, status endpoint, retries, dead-letter queue, access control, and observability.

### 37. Design a FastAPI notification API.

Discuss request validation, user preferences, idempotency keys, database records, message queue, worker retries, provider failover, templates, rate limits, audit logs, and delivery status callbacks.

### 38. Design an API rate limiter.

Discuss per-user/IP/API-key limits, token bucket or sliding window, Redis for shared counters, failure behavior, headers, endpoint-specific limits, and abuse prevention.

### 39. Design an order API.

Discuss product availability, pricing consistency, transactions, idempotent checkout, payment provider webhooks, inventory reservation, retry safety, and audit trails.

### 40. Design a multi-tenant FastAPI backend.

Discuss tenant identification, tenant-aware auth, row-level scoping, indexes including tenant ID, data isolation, quotas, per-tenant config, audit logging, and migration strategy.

## Coding Exercises

### Exercise 1. Build a CRUD API for tasks.

Requirements:

- `POST /tasks`
- `GET /tasks/{task_id}`
- `GET /tasks?completed=true`
- `PATCH /tasks/{task_id}`
- `DELETE /tasks/{task_id}`

Discuss validation, status codes, response models, and persistence.

### Exercise 2. Add API key authentication.

Requirements:

- Read `X-API-Key` from headers.
- Return `401` when missing or invalid.
- Use a dependency so all protected routes share the same logic.
- Override the dependency in tests.

### Exercise 3. Add pagination.

Requirements:

- Accept `limit` and `offset`.
- Enforce sane bounds, such as `1 <= limit <= 100`.
- Return metadata such as total count or next offset.

### Exercise 4. Add idempotency.

Requirements:

- Accept `Idempotency-Key`.
- Return the same result for repeated equivalent requests.
- Reject reused keys with conflicting payloads.
- Store request hash, response, status, and expiry.

## High-Signal Questions To Ask The Interviewer

- What kinds of workloads does this backend handle: CRUD, streaming, data pipelines, real-time, or ML inference?
- What database and queue systems are used?
- How are services deployed and observed?
- How does the team structure FastAPI projects as they grow?
- What are the most common production failure modes for this service?

