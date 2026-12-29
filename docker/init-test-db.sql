-- Only mounted in the disposable PostgreSQL service.
\set ON_ERROR_STOP on
\getenv runner_password TEST_DB_PASSWORD
CREATE ROLE test_runner LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    PASSWORD :'runner_password';
GRANT CONNECT ON DATABASE tasks_test_db TO test_runner;
GRANT USAGE, CREATE ON SCHEMA public TO test_runner;
