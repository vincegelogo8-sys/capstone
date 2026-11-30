-- Account Settings: lets every signed-in person have a profile photo.
-- Back up the database first. Then in phpMyAdmin: click capstone_matcher_db > Import > choose this file.
-- It only ADDS a column. Existing accounts are kept. Running it twice is safe.

ALTER TABLE `users`
  ADD COLUMN IF NOT EXISTS `profile_photo` varchar(100) DEFAULT NULL;
