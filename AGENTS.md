# Development guidelines

- Use English for routes, identifiers, comments, and technical messages. Use Brazilian Portuguese for the web interface and emails.
- Prefer Django's built-in capabilities. Keep views focused on HTTP, forms on input and validation, models and migrations on persistence, and templates on presentation. Extract a helper when it centralizes a shared rule or clarifies a workflow.
- Check organization membership and role on the server for every organization-scoped operation. Reuse the existing organization access guard. Add database constraints for data invariants and use transactions for writes that must succeed together.
- Keep API keys, passwords, and other secrets out of version control. Use environment configuration and synthetic data for tests.
- Run `ruff check`, `ruff format --check`, Django's `check`, `makemigrations --check --dry-run`, and the test suite with PostgreSQL. Cover new rules and regressions through the application's normal entry points when practical.
