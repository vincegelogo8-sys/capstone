-- Phase 2: account details and deactivation.
-- Back up the database first. Then in phpMyAdmin: click capstone_matcher_db > Import > choose this file.
-- It only ADDS things. Existing accounts, assignments and files are kept. Running it twice is safe.

ALTER TABLE `users`
  ADD COLUMN IF NOT EXISTS `full_name` varchar(255) DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS `email` varchar(255) DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS `deactivated_at` datetime DEFAULT NULL;

ALTER TABLE `users`
  ADD UNIQUE INDEX IF NOT EXISTS `users_email_unique` (`email`);

ALTER TABLE `advisers`
  ADD COLUMN IF NOT EXISTS `department` varchar(150) DEFAULT NULL;

CREATE TABLE IF NOT EXISTS `student_profiles` (
  `user_id` int(11) NOT NULL,
  `student_number` varchar(50) NOT NULL,
  `course` varchar(100) NOT NULL,
  `year_level` tinyint(4) NOT NULL,
  `section` varchar(10) NOT NULL,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `student_number_unique` (`student_number`),
  CONSTRAINT `student_profiles_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
