# Supabase database schema

This directory contains the initial SQL schema for the web application.

## Important separation

Create a **separate Supabase project for Upwork AI Assistant** inside the existing Supabase account if/when provisioning is approved. Do not place these tables in the Facebook Reels project's database.

## Applying the migration

1. Confirm the target Supabase project is dedicated to Upwork AI Assistant.
2. Review `migrations/202612140001_initial_web_schema.sql`.
3. Apply it using the Supabase SQL Editor or the Supabase CLI migration workflow.
4. Verify RLS is enabled on every table and test with two distinct authenticated users.

## Included tables

- `profiles`: minimal user profile metadata tied to Supabase Auth.
- `saved_searches`: per-user search criteria.
- `opportunities`: source-labelled live Upwork records or explicitly user-entered local records.
- `agent_devices`: registered Windows Agent devices, without storing browser cookies or Upwork session secrets.
- `agent_sync_runs`: synchronization status and counts.

Every user-owned table has Row Level Security policies tied to `auth.uid()`. The migration has **not** been applied to a live Supabase project and is not proof of deployed authentication or database connectivity.

Saved searches currently in the web browser are local to that browser. They are not yet synchronized with this schema.
