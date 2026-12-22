# Custom user model: the mid-project problem

Django expects `AUTH_USER_MODEL` to be set before the first `migrate` runs. Many other tables reference the user table with foreign keys (admin log entries, permissions, groups, and later appointments), and other apps' migrations depend on `auth.User`. If the user model is swapped after those tables already exist, the migration history no longer matches the database, and Django either errors out or leaves broken foreign keys.

On a live database with real users, I would not simply flip the setting. I would first create a custom user model that matches the existing `auth_user` table (same columns, `db_table = "auth_user"`), write a careful manual migration to move to it, test the whole process on a copy of production data, take a backup, and then add the new fields (such as `full_name`) in later migrations. I would plan a maintenance window or downtime.

Here I can simply reset. ClinicDesk has no real data — only my local `db.sqlite3` with test users. No committed app migration depends on `auth.User`, because `accounts` and `clinic` have no migrations yet. So I delete the local database, create `accounts/migrations/0001_initial.py` with the new user model, and run `migrate` again.
