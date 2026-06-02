-- PostgreSQL init script — runs on first container start
-- Table creation is handled by postgres_engine.py on first connection
-- This file ensures the database + user are ready

-- Grant permissions
GRANT ALL PRIVILEGES ON DATABASE pharma TO pharma;

-- Create extension for better performance
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- Log
SELECT 'PostgreSQL ready for Pharma Voice AI Agent' AS status;
