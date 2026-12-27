\getenv api_password API_DB_PASSWORD
CREATE ROLE desk_api LOGIN PASSWORD :'api_password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO desk_api;
