-- phpMyAdmin SQL Dump
-- version 5.2.1
-- https://www.phpmyadmin.net/
--
-- Host: 127.0.0.1
-- Generation Time: Jul 21, 2026 at 01:27 PM
-- Server version: 10.4.32-MariaDB
-- PHP Version: 8.2.12

SET SQL_MODE = "NO_AUTO_VALUE_ON_ZERO";
START TRANSACTION;
SET time_zone = "+00:00";


/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!40101 SET NAMES utf8mb4 */;

--
-- Database: `capstone_matcher_db`
--

-- --------------------------------------------------------

--
-- Table structure for table `advisers`
--

CREATE TABLE `advisers` (
  `id` int(11) NOT NULL,
  `name` varchar(255) NOT NULL,
  `expertise` text NOT NULL,
  `current_slots` int(11) DEFAULT 0,
  `max_slots` int(11) DEFAULT 5,
  `skill_web_dev` int(11) DEFAULT 0,
  `skill_cybersecurity` int(11) DEFAULT 0,
  `skill_database` int(11) DEFAULT 0,
  `skill_networking` int(11) DEFAULT 0,
  `skill_software_eng` int(11) DEFAULT 0,
  `skill_data_analytics` int(11) DEFAULT 0,
  `skill_systems_analysis` int(11) DEFAULT 0,
  `skill_cloud_computing` int(11) DEFAULT 0,
  `skill_mobile_dev` int(11) DEFAULT 0,
  `calculated_skills_json` text DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

--
-- Dumping data for table `advisers`
--

INSERT INTO `advisers` (`id`, `name`, `expertise`, `current_slots`, `max_slots`, `skill_web_dev`, `skill_cybersecurity`, `skill_database`, `skill_networking`, `skill_software_eng`, `skill_data_analytics`, `skill_systems_analysis`, `skill_cloud_computing`, `skill_mobile_dev`, `calculated_skills_json`) VALUES
(1, 'Prof. Arnold M. Narte', '', 0, 5, 3, 3, 4, 3, 4, 3, 3, 3, 4, '{\"HTML / CSS\":60,\"JavaScript\":80,\"PHP\":60,\"React / Vue\":70,\"REST APIs\":80,\"UI/UX Design\":60,\"Network Security\":50,\"Ethical Hacking\":60,\"Cryptography\":70,\"Incident Response\":50,\"SIEM Tools\":80,\"MySQL / MariaDB\":90,\"PostgreSQL\":70,\"MongoDB\":90,\"SQL Queries\":80,\"Database Design\":90,\"TCP/IP\":70,\"Cisco Routing\":60,\"VPN / Firewall\":70,\"LAN/WAN\":70,\"Network Admin\":40,\"OOP\":80,\"Design Patterns\":70,\"Git / Version Control\":80,\"Agile / Scrum\":70,\"Testing / QA\":80,\"CI/CD\":70,\"Python\":60,\"R Language\":50,\"Excel / Sheets\":60,\"Data Visualization\":70,\"Machine Learning Basics\":40,\"Requirements Gathering\":70,\"Use Case Modeling\":40,\"ER Diagrams\":80,\"DFD\":90,\"Feasibility Study\":60,\"AWS Basics\":60,\"Azure Fundamentals\":40,\"Docker\":70,\"Kubernetes\":50,\"Serverless\":70,\"Android\":60,\"iOS (Swift)\":80,\"React Native\":90,\"Flutter\":50,\"Mobile UI\":70}'),
(2, 'Prof. Arbee Gevela', '', 0, 5, 1, 1, 1, 1, 1, 1, 1, 1, 1, '{\"HTML / CSS\":20,\"JavaScript\":20,\"PHP\":20,\"React / Vue\":20,\"REST APIs\":20,\"UI/UX Design\":20,\"Network Security\":20,\"Ethical Hacking\":20,\"Cryptography\":20,\"Incident Response\":20,\"SIEM Tools\":20,\"MySQL / MariaDB\":20,\"PostgreSQL\":20,\"MongoDB\":20,\"SQL Queries\":20,\"Database Design\":20,\"TCP/IP\":20,\"Cisco Routing\":20,\"VPN / Firewall\":20,\"LAN/WAN\":20,\"Network Admin\":20,\"OOP\":20,\"Design Patterns\":20,\"Git / Version Control\":20,\"Agile / Scrum\":20,\"Testing / QA\":20,\"CI/CD\":20,\"Python\":20,\"R Language\":20,\"Excel / Sheets\":20,\"Data Visualization\":20,\"Machine Learning Basics\":20,\"Requirements Gathering\":20,\"Use Case Modeling\":20,\"ER Diagrams\":20,\"DFD\":20,\"Feasibility Study\":20,\"AWS Basics\":40,\"Azure Fundamentals\":20,\"Docker\":10,\"Kubernetes\":20,\"Serverless\":40,\"Android\":20,\"iOS (Swift)\":20,\"React Native\":40,\"Flutter\":20,\"Mobile UI\":30}'),
(3, 'Prof. Carl Dave Nunez', '', 0, 5, 4, 4, 4, 1, 2, 2, 3, 3, 4, '{\"HTML / CSS\":80,\"JavaScript\":60,\"PHP\":70,\"React / Vue\":80,\"REST APIs\":80,\"UI/UX Design\":70,\"Network Security\":70,\"Ethical Hacking\":80,\"Cryptography\":70,\"Incident Response\":80,\"SIEM Tools\":70,\"MySQL / MariaDB\":50,\"PostgreSQL\":70,\"MongoDB\":90,\"SQL Queries\":80,\"Database Design\":60,\"TCP/IP\":20,\"Cisco Routing\":30,\"VPN / Firewall\":10,\"LAN/WAN\":40,\"Network Admin\":30,\"OOP\":20,\"Design Patterns\":30,\"Git / Version Control\":50,\"Agile / Scrum\":20,\"Testing / QA\":30,\"CI/CD\":30,\"Python\":50,\"R Language\":50,\"Excel / Sheets\":50,\"Data Visualization\":50,\"Machine Learning Basics\":50,\"Requirements Gathering\":60,\"Use Case Modeling\":40,\"ER Diagrams\":50,\"DFD\":70,\"Feasibility Study\":80,\"AWS Basics\":60,\"Azure Fundamentals\":50,\"Docker\":70,\"Kubernetes\":60,\"Serverless\":80,\"Android\":90,\"iOS (Swift)\":80,\"React Native\":80,\"Flutter\":90,\"Mobile UI\":80}'),
(4, 'Hance Tipolo', '', 0, 5, 3, 3, 2, 2, 2, 2, 2, 2, 2, '5');

-- --------------------------------------------------------

--
-- Table structure for table `assignments`
--

CREATE TABLE `assignments` (
  `id` int(11) NOT NULL,
  `student_username` varchar(50) NOT NULL,
  `adviser_id` int(11) NOT NULL,
  `project_title` varchar(255) NOT NULL,
  `assigned_at` timestamp NOT NULL DEFAULT current_timestamp()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- --------------------------------------------------------

--
-- Table structure for table `users`
--

CREATE TABLE `users` (
  `id` int(11) NOT NULL,
  `username` varchar(50) NOT NULL,
  `password` varchar(255) NOT NULL,
  `role` enum('student','teacher','admin') NOT NULL,
  `associated_id` int(11) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

--
-- Dumping data for table `users`
--

INSERT INTO `users` (`id`, `username`, `password`, `role`, `associated_id`) VALUES
(1, 'Vince Harry Gelogo', 'creator12', 'student', NULL),
(3, 'Arnold M. Narte', 'arnold123', 'teacher', 1),
(4, 'Arbee Gevela', 'arbee123', 'teacher', 2),
(6, 'Carl Dave Nunez', 'carl123', 'teacher', 3),
(7, 'Hance Tipolo', 'hance', 'teacher', 4);

--
-- Indexes for dumped tables
--

--
-- Indexes for table `advisers`
--
ALTER TABLE `advisers`
  ADD PRIMARY KEY (`id`);

--
-- Indexes for table `assignments`
--
ALTER TABLE `assignments`
  ADD PRIMARY KEY (`id`),
  ADD KEY `adviser_id` (`adviser_id`);

--
-- Indexes for table `users`
--
ALTER TABLE `users`
  ADD PRIMARY KEY (`id`),
  ADD UNIQUE KEY `username` (`username`);

--
-- AUTO_INCREMENT for dumped tables
--

--
-- AUTO_INCREMENT for table `advisers`
--
ALTER TABLE `advisers`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=5;

--
-- AUTO_INCREMENT for table `assignments`
--
ALTER TABLE `assignments`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=3;

--
-- AUTO_INCREMENT for table `users`
--
ALTER TABLE `users`
  MODIFY `id` int(11) NOT NULL AUTO_INCREMENT, AUTO_INCREMENT=8;

--
-- Constraints for dumped tables
--

--
-- Constraints for table `assignments`
--
ALTER TABLE `assignments`
  ADD CONSTRAINT `assignments_ibfk_1` FOREIGN KEY (`adviser_id`) REFERENCES `advisers` (`id`);
COMMIT;

/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
