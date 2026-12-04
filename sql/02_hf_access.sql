-- Run ONCE as ACCOUNTADMIN:
--   .venv/bin/python scripts/run_sql.py sql/02_hf_access.sql --admin-user YOUR_ADMIN_LOGIN
-- Lets CONVO_ROLE's procedures call Hugging Face (dataset API + its download CDN).
-- Note: trial accounts may not allow external access; if CREATE EXTERNAL ACCESS
-- INTEGRATION fails here, that's the reason.
USE ROLE ACCOUNTADMIN;

CREATE NETWORK RULE IF NOT EXISTS CONVO_DB.CORE.HF_EGRESS
  MODE = EGRESS TYPE = HOST_PORT
  VALUE_LIST = ('huggingface.co', 'us.aws.cdn.hf.co', 'cas-bridge.xethub.hf.co', 'cdn-lfs.hf.co', 'cdn-lfs-us-1.hf.co');

CREATE EXTERNAL ACCESS INTEGRATION IF NOT EXISTS HF_ACCESS
  ALLOWED_NETWORK_RULES = (CONVO_DB.CORE.HF_EGRESS)
  ENABLED = TRUE;

GRANT USAGE ON INTEGRATION HF_ACCESS TO ROLE CONVO_ROLE;
