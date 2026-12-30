-- Migration 014: Persistent Ingestion Jobs (resumable across server restarts)

CREATE TABLE IF NOT EXISTS ingestion_jobs (
    id VARCHAR(64) PRIMARY KEY,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    url VARCHAR(1000) NOT NULL,
    provider_name VARCHAR(50) NOT NULL,
    entity_type VARCHAR(50) NOT NULL,
    title VARCHAR(255) NOT NULL,
    author VARCHAR(255),
    cover_url VARCHAR(500),
    total_tracks INTEGER DEFAULT 1,
    processed_tracks INTEGER DEFAULT 0,
    skipped_tracks INTEGER DEFAULT 0,
    failed_tracks INTEGER DEFAULT 0,
    current_track_title VARCHAR(500),
    current_step VARCHAR(255),
    download_percent INTEGER,
    status VARCHAR(30) NOT NULL DEFAULT 'pending',
    error_message TEXT,
    playlist_id INTEGER,
    album_id INTEGER,
    duplicate_action VARCHAR(30) DEFAULT 'reuse',
    imported_track_ids JSON,
    selected_urls JSON,
    custom_tracks JSON,
    raw_data JSON,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_user_created ON ingestion_jobs(user_id, created_at);
CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_status ON ingestion_jobs(status);
