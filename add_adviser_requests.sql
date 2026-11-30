-- Adviser Requests: a student asks an adviser, and the adviser accepts or declines.
-- Import add_phase2_accounts.sql first if you have not already.
-- Then in phpMyAdmin: click capstone_matcher_db > Import > choose this file.
-- It only ADDS tables. Existing accounts and assignments are kept. Running it twice is safe.

CREATE TABLE IF NOT EXISTS `adviser_requests` (
  `id` int(11) NOT NULL AUTO_INCREMENT,
  `student_id` int(11) NOT NULL,
  `adviser_id` int(11) NOT NULL,
  `project_title` varchar(255) NOT NULL,
  `status` enum('pending','accepted','declined','cancelled') NOT NULL DEFAULT 'pending',
  `created_at` timestamp NOT NULL DEFAULT current_timestamp(),
  `responded_at` datetime DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `adviser_requests_student` (`student_id`, `status`),
  KEY `adviser_requests_adviser` (`adviser_id`, `status`),
  CONSTRAINT `adviser_requests_student_fk` FOREIGN KEY (`student_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `adviser_requests_adviser_fk` FOREIGN KEY (`adviser_id`) REFERENCES `advisers` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Concept proposal PDFs (used by proposals.py). This table was missing from the other SQL files.
-- If you already made it by hand, this line does nothing.
CREATE TABLE IF NOT EXISTS `proposal_files` (
  `student_id` int(11) NOT NULL,
  `original_name` varchar(255) NOT NULL,
  `stored_name` varchar(100) NOT NULL,
  `uploaded_at` timestamp NOT NULL DEFAULT current_timestamp(),
  PRIMARY KEY (`student_id`),
  CONSTRAINT `proposal_files_student` FOREIGN KEY (`student_id`) REFERENCES `users` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
