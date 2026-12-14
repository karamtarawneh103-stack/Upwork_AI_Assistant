# Supabase database schema

This directory contains migrations for the dedicated Upwork AI Assistant Supabase project.

## Project separation

The Upwork application uses its own Supabase project. Do not apply these migrations to the Facebook Reels project or reuse its tables.

## Applied migrations

- `202612140001_initial_web_schema.sql`: creates profiles, saved searches, opportunities, Windows agent devices, and sync-run metadata; enables RLS and user ownership policies.
- `202612140002_restrict_profile_trigger_function.sql`: revokes direct Data API execution of the SECURITY DEFINER profile-creation trigger function from PUBLIC, anon, and authenticated. The Auth trigger continues to invoke it when a user is created.\n- `202612140003_add_proposals_projects_and_tasks.sql`: adds user-isolated proposal drafts, projects, and project tasks with RLS.\n- `202612140004_enforce_same_user_relationships.sql`: enforces composite foreign keys so tasks, projects, and proposals cannot reference another user's project or opportunity.
- `202612140005_expand_professional_profile_fields.sql`: adds user-entered professional profile fields used as factual context for AI assistance.
- `202612140006_add_clients_and_messages.sql`: adds user-isolated client records and message history; message storage and AI suggestions do not send anything to Upwork.

All six migrations have been applied to the dedicated Upwork project. The database currently contains eight application tables and an expanded private professional profile, each with RLS enabled. The Supabase security advisor was rerun after the latest migration and returned no findings.

## Tables

- `profiles`: minimal user profile metadata tied to Supabase Auth.
- `saved_searches`: per-user search criteria.
- `opportunities`: source-labelled live Upwork records or explicitly user-entered local records.
- `agent_devices`: registered Windows Agent devices; no browser cookies or Upwork session secrets are stored.
- `agent_sync_runs`: synchronization status, timestamps, and record counts.
- `proposals`: user-owned proposal drafts and review/approval state; no automated submission.
- `projects`: user-owned project workspaces.
- `project_tasks`: user-owned tasks with explicit human completion approval.

All user-owned table policies are scoped to `auth.uid()`. This database setup does not, by itself, prove that the Windows Agent has completed a real data transfer. Two-user isolation and real signed-in API acceptance tests remain required.
