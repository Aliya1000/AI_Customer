-- Conversation context memory is maintained separately from the full transcript.
ALTER TABLE public.sessions
    ADD COLUMN IF NOT EXISTS conversation_summary TEXT NOT NULL DEFAULT '',
    ADD COLUMN IF NOT EXISTS summary_through_message_id VARCHAR(64) NULL;

-- One atomic row per customer message; each agent keeps its own JSON result.
CREATE TABLE IF NOT EXISTS public.agent_turn_outputs (
    message_id VARCHAR(64) PRIMARY KEY
        REFERENCES public.messages(message_id) ON DELETE CASCADE,
    session_id VARCHAR(64) NOT NULL
        REFERENCES public.sessions(session_id) ON DELETE CASCADE,
    turn_number INTEGER NOT NULL CHECK (turn_number > 0),
    customer_simulation JSONB NULL,
    turn_analysis JSONB NOT NULL,
    knowledge_recommendation JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (session_id, turn_number)
);

CREATE INDEX IF NOT EXISTS idx_agent_turn_outputs_session_turn
    ON public.agent_turn_outputs(session_id, turn_number);

ALTER TABLE public.agent_turn_outputs ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Allow service role full access to agent_turn_outputs"
    ON public.agent_turn_outputs FOR ALL
    TO service_role
    USING (true)
    WITH CHECK (true);

CREATE POLICY "Allow read access to agent_turn_outputs"
    ON public.agent_turn_outputs FOR SELECT
    TO anon, authenticated
    USING (true);

CREATE POLICY "Allow insert access to agent_turn_outputs"
    ON public.agent_turn_outputs FOR INSERT
    TO anon, authenticated
    WITH CHECK (true);
