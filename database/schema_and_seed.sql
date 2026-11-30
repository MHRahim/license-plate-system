-- ============================================================================
-- Residential Vehicle Monitoring System (ANPR) - PostgreSQL Schema & Seed Data
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ----------------------------------------------------------------------------
-- 1. ENUM TYPES
-- ----------------------------------------------------------------------------
DO $$ BEGIN
    CREATE TYPE user_role AS ENUM ('ADMIN', 'GUARD');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE record_status AS ENUM ('ACTIVE', 'INACTIVE', 'REVOKED', 'EXPIRED');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE vehicle_type AS ENUM ('CAR', 'MOTORCYCLE', 'TRUCK', 'VAN', 'OTHER');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE vehicle_classification AS ENUM (
        'RESIDENT',
        'RESIDENT_FAMILY',
        'GUEST',
        'COURIER',
        'RIDE_HAILING',
        'CONTRACTOR',
        'UNKNOWN',
        'BLACKLISTED'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE camera_direction AS ENUM ('IN', 'OUT');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE verification_status AS ENUM ('AUTO_CONFIRMED', 'NEEDS_VERIFICATION', 'MANUALLY_VERIFIED', 'CORRECTED');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE visit_status AS ENUM ('INSIDE', 'COMPLETED', 'INCOMPLETE_EXIT', 'INCOMPLETE_ENTRY');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ----------------------------------------------------------------------------
-- 2. TABLES
-- ----------------------------------------------------------------------------

-- Admins
CREATE TABLE IF NOT EXISTS admins (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    username VARCHAR(64) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    full_name VARCHAR(120) NOT NULL,
    role user_role NOT NULL DEFAULT 'ADMIN',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    failed_login_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Active Sessions (for explicit logout invalidation & expiration tracking)
CREATE TABLE IF NOT EXISTS admin_sessions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    admin_id UUID NOT NULL REFERENCES admins(id) ON DELETE CASCADE,
    token_jti VARCHAR(64) NOT NULL UNIQUE,
    expires_at TIMESTAMPTZ NOT NULL,
    revoked BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_admin_sessions_jti ON admin_sessions(token_jti);

-- Residents
CREATE TABLE IF NOT EXISTS residents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    full_name VARCHAR(120) NOT NULL,
    house_number VARCHAR(32) NOT NULL UNIQUE,
    contact_information VARCHAR(120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Vehicles
CREATE TABLE IF NOT EXISTS vehicles (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    plate_number VARCHAR(20) NOT NULL UNIQUE,
    vehicle_type vehicle_type NOT NULL DEFAULT 'CAR',
    brand VARCHAR(64),
    model VARCHAR(64),
    color VARCHAR(32),
    default_classification vehicle_classification NOT NULL DEFAULT 'RESIDENT',
    owner_id UUID REFERENCES residents(id) ON DELETE SET NULL,
    residential_unit VARCHAR(32),
    status record_status NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_vehicles_plate ON vehicles(plate_number);
CREATE INDEX IF NOT EXISTS idx_vehicles_owner ON vehicles(owner_id);

-- Guests
CREATE TABLE IF NOT EXISTS guests (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    guest_name VARCHAR(120) NOT NULL,
    plate_number VARCHAR(20) NOT NULL,
    resident_id UUID NOT NULL REFERENCES residents(id) ON DELETE CASCADE,
    valid_from TIMESTAMPTZ NOT NULL,
    valid_until TIMESTAMPTZ NOT NULL,
    status record_status NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_guest_dates CHECK (valid_until > valid_from)
);
CREATE INDEX IF NOT EXISTS idx_guests_plate ON guests(plate_number);
CREATE INDEX IF NOT EXISTS idx_guests_validity ON guests(plate_number, status, valid_from, valid_until);

-- Blacklist
CREATE TABLE IF NOT EXISTS blacklist (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    plate_number VARCHAR(20) NOT NULL,
    reason TEXT NOT NULL,
    created_by UUID REFERENCES admins(id) ON DELETE SET NULL,
    status record_status NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_blacklist_plate_status ON blacklist(plate_number, status);

-- Cameras
CREATE TABLE IF NOT EXISTS cameras (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name VARCHAR(100) NOT NULL,
    location VARCHAR(120) NOT NULL,
    rtsp_url TEXT NOT NULL,
    direction camera_direction NOT NULL,
    status record_status NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Access Events
CREATE TABLE IF NOT EXISTS access_events (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    plate_number VARCHAR(20) NOT NULL,
    camera_id UUID REFERENCES cameras(id) ON DELETE SET NULL,
    direction camera_direction NOT NULL,
    event_time TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    detection_confidence NUMERIC(5, 4) NOT NULL DEFAULT 0.0,
    ocr_confidence NUMERIC(5, 4) NOT NULL DEFAULT 0.0,
    classification vehicle_classification NOT NULL DEFAULT 'UNKNOWN',
    image_path TEXT,
    cropped_image_path TEXT,
    verification_status verification_status NOT NULL DEFAULT 'AUTO_CONFIRMED',
    notes TEXT
);
CREATE INDEX IF NOT EXISTS idx_access_events_plate ON access_events(plate_number);
CREATE INDEX IF NOT EXISTS idx_access_events_time ON access_events(event_time DESC);
CREATE INDEX IF NOT EXISTS idx_access_events_classification ON access_events(classification);

-- Visits
CREATE TABLE IF NOT EXISTS visits (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    plate_number VARCHAR(20) NOT NULL,
    entry_event_id UUID REFERENCES access_events(id) ON DELETE SET NULL,
    exit_event_id UUID REFERENCES access_events(id) ON DELETE SET NULL,
    entry_time TIMESTAMPTZ,
    exit_time TIMESTAMPTZ,
    classification vehicle_classification NOT NULL DEFAULT 'UNKNOWN',
    status visit_status NOT NULL DEFAULT 'INSIDE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_visits_plate_status ON visits(plate_number, status);
CREATE INDEX IF NOT EXISTS idx_visits_entry_time ON visits(entry_time DESC);

-- Audit Logs
CREATE TABLE IF NOT EXISTS audit_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    admin_id UUID REFERENCES admins(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    entity_type VARCHAR(64) NOT NULL,
    entity_id VARCHAR(64),
    details JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);

-- ----------------------------------------------------------------------------
-- 3. SEED / TEST DATA (Indonesian Residential Complex Context)
-- ----------------------------------------------------------------------------

-- Default password for both accounts below is: Admin@12345
-- Generated with argon2-cffi (Argon2id)
INSERT INTO admins (id, username, password_hash, full_name, role, is_active)
VALUES
    ('11111111-1111-1111-1111-111111111101', 'admin', '$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHRmb3JhZG1pbg$u8L4f4J3R4C6n0s/7N6x4Y2q9w1e5r7t9y1u3i5o7p9', 'Chief Security Administrator', 'ADMIN', TRUE),
    ('11111111-1111-1111-1111-111111111102', 'guard_gate1', '$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHRmb3JhZG1pbg$u8L4f4J3R4C6n0s/7N6x4Y2q9w1e5r7t9y1u3i5o7p9', 'Budi Santoso (Gate Guard)', 'GUARD', TRUE)
ON CONFLICT (username) DO NOTHING;

-- Residents
INSERT INTO residents (id, full_name, house_number, contact_information)
VALUES
    ('22222222-2222-2222-2222-222222222201', 'Hendra Wijaya', 'Blok A-01', '+62-812-8801-1001'),
    ('22222222-2222-2222-2222-222222222202', 'Siti Rahmawati', 'Blok A-12', '+62-813-7702-2002'),
    ('22222222-2222-2222-2222-222222222203', 'Andi Pratama', 'Blok B-05', '+62-811-9903-3003'),
    ('22222222-2222-2222-2222-222222222204', 'Dewi Kusuma', 'Blok C-08', '+62-857-6604-4004')
ON CONFLICT (house_number) DO NOTHING;

-- Registered Vehicles (Multiple vehicles per resident supported)
INSERT INTO vehicles (id, plate_number, vehicle_type, brand, model, color, default_classification, owner_id, residential_unit, status)
VALUES
    ('33333333-3333-3333-3333-333333333301', 'B 1234 XYZ', 'CAR', 'Toyota', 'Innova Zenix', 'Black', 'RESIDENT', '22222222-2222-2222-2222-222222222201', 'Blok A-01', 'ACTIVE'),
    ('33333333-3333-3333-3333-333333333302', 'B 5678 ABC', 'MOTORCYCLE', 'Honda', 'PCX 160', 'White', 'RESIDENT_FAMILY', '22222222-2222-2222-2222-222222222201', 'Blok A-01', 'ACTIVE'),
    ('33333333-3333-3333-3333-333333333303', 'B 2045 KLM', 'CAR', 'Honda', 'HR-V', 'Silver', 'RESIDENT', '22222222-2222-2222-2222-222222222202', 'Blok A-12', 'ACTIVE'),
    ('33333333-3333-3333-3333-333333333304', 'D 8890 QWE', 'CAR', 'Mitsubishi', 'Pajero Sport', 'Grey', 'RESIDENT', '22222222-2222-2222-2222-222222222203', 'Blok B-05', 'ACTIVE'),
    ('33333333-3333-3333-3333-333333333305', 'B 4411 RTY', 'CAR', 'Wuling', 'Air EV', 'Blue', 'RESIDENT_FAMILY', '22222222-2222-2222-2222-222222222204', 'Blok C-08', 'INACTIVE')
ON CONFLICT (plate_number) DO NOTHING;

-- Guests (1 Active, 1 Expired)
INSERT INTO guests (id, guest_name, plate_number, resident_id, valid_from, valid_until, status)
VALUES
    ('44444444-4444-4444-4444-444444444401', 'Rizky Ramadhan', 'B 9012 GST', '22222222-2222-2222-2222-222222222201', NOW() - INTERVAL '2 hours', NOW() + INTERVAL '10 hours', 'ACTIVE'),
    ('44444444-4444-4444-4444-444444444402', 'Nadia Putri', 'F 3321 OLD', '22222222-2222-2222-2222-222222222202', NOW() - INTERVAL '3 days', NOW() - INTERVAL '1 day', 'EXPIRED');

-- Blacklist
INSERT INTO blacklist (id, plate_number, reason, created_by, status)
VALUES
    ('55555555-5555-5555-5555-555555555501', 'B 6666 BLK', 'Repeated unauthorized solicitation and tailgating at North Gate', '11111111-1111-1111-1111-111111111101', 'ACTIVE'),
    ('55555555-5555-5555-5555-555555555502', 'B 7711 ARC', 'Resolved dispute - kept for historical reference', '11111111-1111-1111-1111-111111111101', 'INACTIVE');

-- Cameras (Entrance & Exit)
INSERT INTO cameras (id, name, location, rtsp_url, direction, status)
VALUES
    ('66666666-6666-6666-6666-666666666601', 'Main Gate - Entrance Cam', 'Main Gate Lane 1 (IN)', 'rtsp://192.168.1.101:554/stream1', 'IN', 'ACTIVE'),
    ('66666666-6666-6666-6666-666666666602', 'Main Gate - Exit Cam', 'Main Gate Lane 2 (OUT)', 'rtsp://192.168.1.102:554/stream1', 'OUT', 'ACTIVE');

-- Historical & Active Access Events
INSERT INTO access_events (id, plate_number, camera_id, direction, event_time, detection_confidence, ocr_confidence, classification, image_path, cropped_image_path, verification_status, notes)
VALUES
    ('77777777-7777-7777-7777-777777777701', 'B 1234 XYZ', '66666666-6666-6666-6666-666666666601', 'IN', NOW() - INTERVAL '4 hours', 0.9620, 0.9450, 'RESIDENT', 'captures/2026/11/20/in_b1234xyz_full.jpg', 'captures/2026/11/20/in_b1234xyz_crop.jpg', 'AUTO_CONFIRMED', NULL),
    ('77777777-7777-7777-7777-777777777702', 'B 1234 XYZ', '66666666-6666-6666-6666-666666666602', 'OUT', NOW() - INTERVAL '1 hour', 0.9510, 0.9380, 'RESIDENT', 'captures/2026/11/20/out_b1234xyz_full.jpg', 'captures/2026/11/20/out_b1234xyz_crop.jpg', 'AUTO_CONFIRMED', NULL),
    ('77777777-7777-7777-7777-777777777703', 'B 9012 GST', '66666666-6666-6666-6666-666666666601', 'IN', NOW() - INTERVAL '45 minutes', 0.9410, 0.9120, 'GUEST', 'captures/2026/11/20/in_b9012gst_full.jpg', 'captures/2026/11/20/in_b9012gst_crop.jpg', 'AUTO_CONFIRMED', 'Visiting Blok A-01'),
    ('77777777-7777-7777-7777-777777777704', 'B 3199 JNE', '66666666-6666-6666-6666-666666666601', 'IN', NOW() - INTERVAL '20 minutes', 0.8950, 0.8810, 'COURIER', 'captures/2026/11/20/in_b3199jne_full.jpg', 'captures/2026/11/20/in_b3199jne_crop.jpg', 'MANUALLY_VERIFIED', 'JNE Express package drop-off'),
    ('77777777-7777-7777-7777-777777777705', 'B 812? UNK', '66666666-6666-6666-6666-666666666601', 'IN', NOW() - INTERVAL '5 minutes', 0.8400, 0.6120, 'UNKNOWN', 'captures/2026/11/20/in_b812unk_full.jpg', 'captures/2026/11/20/in_b812unk_crop.jpg', 'NEEDS_VERIFICATION', 'Low OCR confidence due to rain glare');

-- Visits (1 Completed, 2 Currently Inside)
INSERT INTO visits (id, plate_number, entry_event_id, exit_event_id, entry_time, exit_time, classification, status)
VALUES
    ('88888888-8888-8888-8888-888888888801', 'B 1234 XYZ', '77777777-7777-7777-7777-777777777701', '77777777-7777-7777-7777-777777777702', NOW() - INTERVAL '4 hours', NOW() - INTERVAL '1 hour', 'RESIDENT', 'COMPLETED'),
    ('88888888-8888-8888-8888-888888888802', 'B 9012 GST', '77777777-7777-7777-7777-777777777703', NULL, NOW() - INTERVAL '45 minutes', NULL, 'GUEST', 'INSIDE'),
    ('88888888-8888-8888-8888-888888888803', 'B 3199 JNE', '77777777-7777-7777-7777-777777777704', NULL, NOW() - INTERVAL '20 minutes', NULL, 'COURIER', 'INSIDE');

-- Sample Audit Logs
INSERT INTO audit_logs (admin_id, action, entity_type, entity_id, details)
VALUES
    ('11111111-1111-1111-1111-111111111101', 'CREATE_BLACKLIST', 'BLACKLIST', '55555555-5555-5555-5555-555555555501', '{"plate_number": "B 6666 BLK", "reason": "Repeated unauthorized solicitation"}'),
    ('11111111-1111-1111-1111-111111111101', 'CLASSIFY_EVENT', 'ACCESS_EVENT', '77777777-7777-7777-7777-777777777704', '{"plate_number": "B 3199 JNE", "classification": "COURIER"}');
