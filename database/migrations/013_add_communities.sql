-- Migration 013: Music Communities (Public Channels & Artist Pages)

CREATE TABLE IF NOT EXISTS communities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_chat_id BIGINT NOT NULL UNIQUE,
    slug VARCHAR(120) NOT NULL UNIQUE,
    username VARCHAR(255),
    title VARCHAR(255) NOT NULL,
    description TEXT,
    kind VARCHAR(30) NOT NULL DEFAULT 'public',
    avatar_file_id VARCHAR(255),
    cover_file_id VARCHAR(255),
    owner_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    is_public BOOLEAN NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT 1,
    pinned_post_id INTEGER,
    external_links JSON,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_communities_owner ON communities(owner_id);
CREATE INDEX IF NOT EXISTS idx_communities_public ON communities(is_public, is_active);
CREATE INDEX IF NOT EXISTS idx_communities_slug ON communities(slug);

CREATE TABLE IF NOT EXISTS community_posts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    tg_message_id BIGINT NOT NULL,
    tg_media_group_id VARCHAR(100),
    reply_to_msg_id BIGINT,
    text TEXT,
    hashtags JSON,
    links JSON,
    photos JSON,
    has_pending_audio BOOLEAN NOT NULL DEFAULT 0,
    has_pending_photo BOOLEAN NOT NULL DEFAULT 0,
    pending_media_msg_ids JSON,
    media_hints JSON,
    tg_post_url VARCHAR(500),
    is_pinned BOOLEAN NOT NULL DEFAULT 0,
    published_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(community_id, tg_message_id)
);

CREATE INDEX IF NOT EXISTS idx_community_posts_comm_date ON community_posts(community_id, published_at);
CREATE INDEX IF NOT EXISTS idx_community_posts_media_group ON community_posts(community_id, tg_media_group_id);

CREATE TABLE IF NOT EXISTS community_post_tracks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES community_posts(id) ON DELETE CASCADE,
    track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
    tg_message_id BIGINT,
    position INTEGER DEFAULT 0,
    UNIQUE(post_id, track_id)
);

CREATE INDEX IF NOT EXISTS idx_community_post_tracks_track ON community_post_tracks(track_id);

CREATE TABLE IF NOT EXISTS community_follows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    community_id INTEGER NOT NULL REFERENCES communities(id) ON DELETE CASCADE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(user_id, community_id)
);

CREATE INDEX IF NOT EXISTS idx_community_follow_user ON community_follows(user_id);
CREATE INDEX IF NOT EXISTS idx_community_follow_comm ON community_follows(community_id);

CREATE TABLE IF NOT EXISTS community_post_likes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    post_id INTEGER NOT NULL REFERENCES community_posts(id) ON DELETE CASCADE,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(post_id, user_id)
);

CREATE INDEX IF NOT EXISTS idx_community_post_like_post ON community_post_likes(post_id);

ALTER TABLE playlists ADD COLUMN community_id INTEGER REFERENCES communities(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_playlists_community ON playlists(community_id);
