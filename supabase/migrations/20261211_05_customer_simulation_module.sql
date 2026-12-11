-- ==============================================================================
-- 05. Customer Simulation Agent Module Schema, RLS, Indexes & Triggers
-- ==============================================================================
-- Additive migration for the Customer Simulation Agent module.
-- Preserves all existing team tables (products, sessions, messages, etc.).

-- 1. Customer Profiles Table
CREATE TABLE IF NOT EXISTS public.customer_profiles (
    profile_id VARCHAR(64) PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL DEFAULT 'default-trainee',
    customer_code VARCHAR(32) NOT NULL,
    customer_name VARCHAR(255) NOT NULL,
    product_name VARCHAR(255) NOT NULL,
    order_id VARCHAR(64) NOT NULL,
    customer_issue TEXT NOT NULL,
    previous_interaction_history JSONB NOT NULL DEFAULT '[]'::jsonb,
    hidden_details JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Simulation Sessions Table
CREATE TABLE IF NOT EXISTS public.simulation_sessions (
    simulation_id VARCHAR(64) PRIMARY KEY,
    user_id VARCHAR(128) NOT NULL DEFAULT 'default-trainee',
    profile_id VARCHAR(64) NOT NULL REFERENCES public.customer_profiles(profile_id) ON DELETE CASCADE,
    scenario_key VARCHAR(64) NOT NULL,
    scenario_title VARCHAR(255) NOT NULL,
    scenario_details JSONB NOT NULL DEFAULT '{}'::jsonb,
    personality VARCHAR(32) NOT NULL
        CHECK (personality IN ('angry', 'polite', 'confused', 'impatient', 'frustrated')),
    difficulty VARCHAR(16) NOT NULL
        CHECK (difficulty IN ('easy', 'medium', 'hard')),
    current_emotion VARCHAR(64) NOT NULL DEFAULT 'neutral',
    emotion_score INTEGER NOT NULL DEFAULT 50
        CHECK (emotion_score >= 0 AND emotion_score <= 100),
    revealed_stage INTEGER NOT NULL DEFAULT 0
        CHECK (revealed_stage >= 0),
    status VARCHAR(32) NOT NULL DEFAULT 'created'
        CHECK (status IN ('created', 'active', 'completed')),
    llm_mode VARCHAR(32) NOT NULL DEFAULT 'openai'
        CHECK (llm_mode IN ('openai', 'demo')),
    evaluation_report JSONB DEFAULT NULL,
    started_at TIMESTAMPTZ,
    ended_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.simulation_sessions
    ADD COLUMN IF NOT EXISTS evaluation_report JSONB DEFAULT NULL;

-- 3. Simulation Messages Table
CREATE TABLE IF NOT EXISTS public.simulation_messages (
    message_id VARCHAR(64) PRIMARY KEY,
    simulation_id VARCHAR(64) NOT NULL REFERENCES public.simulation_sessions(simulation_id) ON DELETE CASCADE,
    user_id VARCHAR(128) NOT NULL DEFAULT 'default-trainee',
    sender VARCHAR(32) NOT NULL
        CHECK (sender IN ('customer', 'trainee', 'system')),
    message_text TEXT NOT NULL,
    emotion_state VARCHAR(64),
    revealed_clue TEXT,
    model_used VARCHAR(128),
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes
CREATE INDEX IF NOT EXISTS idx_customer_profiles_user_id
    ON public.customer_profiles(user_id);
CREATE INDEX IF NOT EXISTS idx_sim_sessions_user_id_created
    ON public.simulation_sessions(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_sim_sessions_status
    ON public.simulation_sessions(status);
CREATE INDEX IF NOT EXISTS idx_sim_messages_sim_id_ts
    ON public.simulation_messages(simulation_id, timestamp ASC);

-- Trigger for automatic updated_at maintenance
CREATE OR REPLACE FUNCTION public.set_simulation_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_simulation_sessions_updated_at ON public.simulation_sessions;
CREATE TRIGGER trg_simulation_sessions_updated_at
    BEFORE UPDATE ON public.simulation_sessions
    FOR EACH ROW
    EXECUTE FUNCTION public.set_simulation_updated_at();

-- Enable Row Level Security (RLS)
ALTER TABLE public.customer_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.simulation_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.simulation_messages ENABLE ROW LEVEL SECURITY;

-- Service Role Policies (FastAPI backend server using SUPABASE_SERVICE_ROLE_KEY)
DROP POLICY IF EXISTS "Service role full access to customer_profiles" ON public.customer_profiles;
CREATE POLICY "Service role full access to customer_profiles"
    ON public.customer_profiles FOR ALL
    TO service_role
    USING (true)
    WITH CHECK (true);

DROP POLICY IF EXISTS "Service role full access to simulation_sessions" ON public.simulation_sessions;
CREATE POLICY "Service role full access to simulation_sessions"
    ON public.simulation_sessions FOR ALL
    TO service_role
    USING (true)
    WITH CHECK (true);

DROP POLICY IF EXISTS "Service role full access to simulation_messages" ON public.simulation_messages;
CREATE POLICY "Service role full access to simulation_messages"
    ON public.simulation_messages FOR ALL
    TO service_role
    USING (true)
    WITH CHECK (true);

-- Authenticated User-Specific Access Policies (Supabase Auth JWT users)
DROP POLICY IF EXISTS "Users read own customer_profiles" ON public.customer_profiles;
CREATE POLICY "Users read own customer_profiles"
    ON public.customer_profiles FOR SELECT
    TO authenticated
    USING (user_id = auth.uid()::text);

DROP POLICY IF EXISTS "Users insert own customer_profiles" ON public.customer_profiles;
CREATE POLICY "Users insert own customer_profiles"
    ON public.customer_profiles FOR INSERT
    TO authenticated
    WITH CHECK (user_id = auth.uid()::text);

DROP POLICY IF EXISTS "Users read own simulation_sessions" ON public.simulation_sessions;
CREATE POLICY "Users read own simulation_sessions"
    ON public.simulation_sessions FOR SELECT
    TO authenticated
    USING (user_id = auth.uid()::text);

DROP POLICY IF EXISTS "Users insert own simulation_sessions" ON public.simulation_sessions;
CREATE POLICY "Users insert own simulation_sessions"
    ON public.simulation_sessions FOR INSERT
    TO authenticated
    WITH CHECK (user_id = auth.uid()::text);

DROP POLICY IF EXISTS "Users update own simulation_sessions" ON public.simulation_sessions;
CREATE POLICY "Users update own simulation_sessions"
    ON public.simulation_sessions FOR UPDATE
    TO authenticated
    USING (user_id = auth.uid()::text)
    WITH CHECK (user_id = auth.uid()::text);

DROP POLICY IF EXISTS "Users delete own simulation_sessions" ON public.simulation_sessions;
CREATE POLICY "Users delete own simulation_sessions"
    ON public.simulation_sessions FOR DELETE
    TO authenticated
    USING (user_id = auth.uid()::text);

DROP POLICY IF EXISTS "Users read own simulation_messages" ON public.simulation_messages;
CREATE POLICY "Users read own simulation_messages"
    ON public.simulation_messages FOR SELECT
    TO authenticated
    USING (user_id = auth.uid()::text);

DROP POLICY IF EXISTS "Users insert own simulation_messages" ON public.simulation_messages;
CREATE POLICY "Users insert own simulation_messages"
    ON public.simulation_messages FOR INSERT
    TO authenticated
    WITH CHECK (user_id = auth.uid()::text);

-- Grants (Backend server uses service_role; authenticated users access own rows via RLS)
GRANT USAGE ON SCHEMA public TO authenticated, service_role;
GRANT ALL ON public.customer_profiles TO service_role;
GRANT ALL ON public.simulation_sessions TO service_role;
GRANT ALL ON public.simulation_messages TO service_role;
GRANT SELECT, INSERT ON public.customer_profiles TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.simulation_sessions TO authenticated;
GRANT SELECT, INSERT ON public.simulation_messages TO authenticated;
