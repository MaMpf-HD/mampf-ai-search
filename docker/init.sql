CREATE EXTENSION IF NOT EXISTS vector;

CREATE OR REPLACE FUNCTION make_tsvector(lang varchar, txt varchar)
RETURNS tsvector
IMMUTABLE
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN to_tsvector(lang::regconfig, txt);
EXCEPTION WHEN OTHERS THEN
    RETURN to_tsvector('simple'::regconfig, txt);
END;
$$;