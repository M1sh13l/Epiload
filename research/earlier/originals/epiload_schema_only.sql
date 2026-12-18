-- EpiLoad schema only (no records)

CREATE TABLE `assessment_corrections` (
  `correction_id` int NOT NULL AUTO_INCREMENT,
  `assessment_id` int NOT NULL,
  `patient_id` int NOT NULL,
  `original_predicted_triage_level` int DEFAULT NULL,
  `original_triage_name` varchar(50) DEFAULT NULL,
  `clinician_confirmed_level` int NOT NULL,
  `clinician_confirmed_name` varchar(50) NOT NULL,
  `correction_reason` text,
  `corrected_by_user_id` int DEFAULT NULL,
  `corrected_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`correction_id`),
  KEY `assessment_id` (`assessment_id`),
  KEY `patient_id` (`patient_id`),
  KEY `corrected_by_user_id` (`corrected_by_user_id`),
  CONSTRAINT `assessment_corrections_ibfk_1` FOREIGN KEY (`assessment_id`) REFERENCES `patient_assessments` (`assessment_id`) ON DELETE CASCADE,
  CONSTRAINT `assessment_corrections_ibfk_2` FOREIGN KEY (`patient_id`) REFERENCES `patients` (`patient_id`) ON DELETE CASCADE,
  CONSTRAINT `assessment_corrections_ibfk_3` FOREIGN KEY (`corrected_by_user_id`) REFERENCES `users` (`user_id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=8 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `auth_sessions` (
  `session_token_hash` char(64) NOT NULL,
  `user_id` int NOT NULL,
  `expires_at` datetime NOT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`session_token_hash`),
  KEY `user_id` (`user_id`),
  CONSTRAINT `auth_sessions_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `forecasts` (
  `forecast_id` int NOT NULL AUTO_INCREMENT,
  `provider_code` varchar(100) DEFAULT NULL,
  `department` varchar(100) DEFAULT NULL,
  `day_1` decimal(10,2) DEFAULT NULL,
  `day_2` decimal(10,2) DEFAULT NULL,
  `day_3` decimal(10,2) DEFAULT NULL,
  `day_4` decimal(10,2) DEFAULT NULL,
  `day_5` decimal(10,2) DEFAULT NULL,
  `day_6` decimal(10,2) DEFAULT NULL,
  `day_7` decimal(10,2) DEFAULT NULL,
  `target` varchar(100) DEFAULT NULL,
  `clinical_validation` tinyint(1) DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`forecast_id`)
) ENGINE=InnoDB AUTO_INCREMENT=6 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hospital_capacity` (
  `capacity_id` int NOT NULL AUTO_INCREMENT,
  `hospital_id` varchar(20) NOT NULL,
  `department` varchar(100) NOT NULL,
  `record_date` date NOT NULL,
  `occupied_count` int DEFAULT NULL,
  `staffed_capacity` int DEFAULT NULL,
  `available_capacity` int DEFAULT NULL,
  `occupancy_percent` decimal(6,2) DEFAULT NULL,
  `source_type` varchar(50) DEFAULT NULL,
  `recorded_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`capacity_id`),
  KEY `hospital_id` (`hospital_id`),
  CONSTRAINT `hospital_capacity_ibfk_1` FOREIGN KEY (`hospital_id`) REFERENCES `hospitals` (`hospital_id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=1950 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hospital_operational_capacity` (
  `capacity_id` int NOT NULL AUTO_INCREMENT,
  `hospital_id` varchar(20) NOT NULL,
  `department` varchar(100) NOT NULL,
  `staffed_capacity` int NOT NULL,
  `occupied_count` int NOT NULL DEFAULT '0',
  `reserved_count` int NOT NULL DEFAULT '0',
  `source_type` varchar(50) NOT NULL DEFAULT 'operational_live',
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`capacity_id`),
  UNIQUE KEY `uq_operational_capacity` (`hospital_id`,`department`),
  KEY `idx_operational_capacity_hospital` (`hospital_id`),
  CONSTRAINT `hospital_operational_capacity_ibfk_1` FOREIGN KEY (`hospital_id`) REFERENCES `hospitals` (`hospital_id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=16 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `hospitals` (
  `hospital_id` varchar(20) NOT NULL,
  `name` varchar(150) NOT NULL,
  `capacity_ed` int DEFAULT NULL,
  `capacity_critical` int DEFAULT NULL,
  `capacity_ward` int DEFAULT NULL,
  `arrivals_per_day` int DEFAULT NULL,
  `capabilities` json DEFAULT NULL,
  `latitude` decimal(10,7) DEFAULT NULL,
  `longitude` decimal(10,7) DEFAULT NULL,
  `source_type` varchar(50) DEFAULT NULL,
  `is_real_hospital` tinyint(1) DEFAULT '0',
  PRIMARY KEY (`hospital_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `notifications` (
  `notification_id` bigint NOT NULL AUTO_INCREMENT,
  `recipient_user_id` int NOT NULL,
  `event_id` bigint DEFAULT NULL,
  `severity` varchar(20) NOT NULL DEFAULT 'INFORMATION',
  `title` varchar(180) NOT NULL,
  `message` text,
  `entity_type` varchar(60) DEFAULT NULL,
  `entity_id` varchar(120) DEFAULT NULL,
  `is_read` tinyint(1) NOT NULL DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `read_at` datetime DEFAULT NULL,
  PRIMARY KEY (`notification_id`),
  KEY `idx_notifications_user` (`recipient_user_id`,`is_read`,`notification_id`),
  KEY `event_id` (`event_id`),
  CONSTRAINT `notifications_ibfk_1` FOREIGN KEY (`recipient_user_id`) REFERENCES `users` (`user_id`) ON DELETE CASCADE,
  CONSTRAINT `notifications_ibfk_2` FOREIGN KEY (`event_id`) REFERENCES `system_events` (`event_id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=80 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `operational_alerts` (
  `alert_id` bigint NOT NULL AUTO_INCREMENT,
  `hospital_id` varchar(20) NOT NULL,
  `department` varchar(100) NOT NULL,
  `alert_type` varchar(80) NOT NULL,
  `severity` varchar(20) NOT NULL,
  `title` varchar(180) NOT NULL,
  `message` text NOT NULL,
  `metric_value` decimal(10,2) DEFAULT NULL,
  `threshold_value` decimal(10,2) DEFAULT NULL,
  `status` varchar(20) NOT NULL DEFAULT 'ACTIVE',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `resolved_at` datetime DEFAULT NULL,
  PRIMARY KEY (`alert_id`),
  KEY `idx_operational_alerts` (`hospital_id`,`status`,`department`,`alert_type`),
  CONSTRAINT `operational_alerts_ibfk_1` FOREIGN KEY (`hospital_id`) REFERENCES `hospitals` (`hospital_id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `patient_assessments` (
  `assessment_id` int NOT NULL AUTO_INCREMENT,
  `patient_id` int NOT NULL,
  `predicted_triage_level` int DEFAULT NULL,
  `triage_name` varchar(50) DEFAULT NULL,
  `confidence` decimal(6,4) DEFAULT NULL,
  `triage_scale` varchar(50) DEFAULT NULL,
  `clinical_validation` tinyint(1) DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`assessment_id`),
  KEY `patient_id` (`patient_id`),
  CONSTRAINT `patient_assessments_ibfk_1` FOREIGN KEY (`patient_id`) REFERENCES `patients` (`patient_id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=21 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `patient_bed_assignments` (
  `assignment_id` bigint NOT NULL AUTO_INCREMENT,
  `patient_id` int NOT NULL,
  `hospital_id` varchar(20) NOT NULL,
  `department` varchar(100) NOT NULL,
  `status` varchar(30) NOT NULL DEFAULT 'ACTIVE',
  `started_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `ended_at` datetime DEFAULT NULL,
  `end_reason` varchar(50) DEFAULT NULL,
  `created_by_user_id` int DEFAULT NULL,
  PRIMARY KEY (`assignment_id`),
  KEY `idx_bed_assignments_patient` (`patient_id`,`status`),
  KEY `idx_bed_assignments_hospital_department` (`hospital_id`,`department`,`status`),
  KEY `created_by_user_id` (`created_by_user_id`),
  CONSTRAINT `patient_bed_assignments_ibfk_1` FOREIGN KEY (`patient_id`) REFERENCES `patients` (`patient_id`) ON DELETE CASCADE,
  CONSTRAINT `patient_bed_assignments_ibfk_2` FOREIGN KEY (`hospital_id`) REFERENCES `hospitals` (`hospital_id`) ON DELETE CASCADE,
  CONSTRAINT `patient_bed_assignments_ibfk_3` FOREIGN KEY (`created_by_user_id`) REFERENCES `users` (`user_id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=11 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `patient_clinical_details` (
  `patient_id` int NOT NULL,
  `symptoms` json DEFAULT NULL,
  `symptom_onset` varchar(120) DEFAULT NULL,
  `symptom_notes` text,
  `medical_history` json DEFAULT NULL,
  `history_notes` text,
  `history_source` varchar(80) DEFAULT NULL,
  `clinical_indicators` json DEFAULT NULL,
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`patient_id`),
  CONSTRAINT `patient_clinical_details_ibfk_1` FOREIGN KEY (`patient_id`) REFERENCES `patients` (`patient_id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `patient_vitals` (
  `vital_id` int NOT NULL AUTO_INCREMENT,
  `patient_id` int NOT NULL,
  `heart_rate` decimal(8,2) DEFAULT NULL,
  `respiratory_rate` decimal(8,2) DEFAULT NULL,
  `spo2` decimal(8,2) DEFAULT NULL,
  `temperature_c` decimal(8,2) DEFAULT NULL,
  `systolic_bp` decimal(8,2) DEFAULT NULL,
  `diastolic_bp` decimal(8,2) DEFAULT NULL,
  `pain_score` decimal(8,2) DEFAULT NULL,
  `measurement_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `recorded_by_user_id` int DEFAULT NULL,
  PRIMARY KEY (`vital_id`),
  KEY `patient_id` (`patient_id`),
  CONSTRAINT `patient_vitals_ibfk_1` FOREIGN KEY (`patient_id`) REFERENCES `patients` (`patient_id`) ON DELETE CASCADE
) ENGINE=InnoDB AUTO_INCREMENT=12 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `patients` (
  `patient_id` int NOT NULL AUTO_INCREMENT,
  `patient_reference` varchar(100) NOT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `full_name` varchar(150) DEFAULT NULL,
  `age` decimal(6,2) DEFAULT NULL,
  `sex` varchar(20) DEFAULT NULL,
  `department` varchar(120) DEFAULT NULL,
  `status` varchar(80) DEFAULT 'Waiting Assessment',
  `current_location` varchar(120) DEFAULT NULL,
  `arrival_method` varchar(60) DEFAULT NULL,
  `arrival_datetime` datetime DEFAULT NULL,
  `primary_complaint` varchar(180) DEFAULT NULL,
  `created_by_user_id` int DEFAULT NULL,
  `hospital_id` varchar(20) DEFAULT NULL,
  PRIMARY KEY (`patient_id`),
  UNIQUE KEY `patient_reference` (`patient_reference`)
) ENGINE=InnoDB AUTO_INCREMENT=9 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `recommendations` (
  `recommendation_id` int NOT NULL AUTO_INCREMENT,
  `patient_reference` varchar(100) DEFAULT NULL,
  `referring_hospital_id` varchar(20) DEFAULT NULL,
  `recommended_hospital_id` varchar(20) DEFAULT NULL,
  `department` varchar(100) DEFAULT NULL,
  `rank_position` int DEFAULT NULL,
  `recommendation_score` decimal(6,2) DEFAULT NULL,
  `available_capacity` int DEFAULT NULL,
  `distance_km` decimal(8,2) DEFAULT NULL,
  `occupancy_trend` decimal(8,2) DEFAULT NULL,
  `decision_type` varchar(100) DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`recommendation_id`),
  KEY `referring_hospital_id` (`referring_hospital_id`),
  KEY `recommended_hospital_id` (`recommended_hospital_id`),
  CONSTRAINT `recommendations_ibfk_1` FOREIGN KEY (`referring_hospital_id`) REFERENCES `hospitals` (`hospital_id`),
  CONSTRAINT `recommendations_ibfk_2` FOREIGN KEY (`recommended_hospital_id`) REFERENCES `hospitals` (`hospital_id`)
) ENGINE=InnoDB AUTO_INCREMENT=49 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `system_events` (
  `event_id` bigint NOT NULL AUTO_INCREMENT,
  `event_type` varchar(80) NOT NULL,
  `hospital_id` varchar(20) DEFAULT NULL,
  `secondary_hospital_id` varchar(20) DEFAULT NULL,
  `actor_user_id` int DEFAULT NULL,
  `entity_type` varchar(60) DEFAULT NULL,
  `entity_id` varchar(120) DEFAULT NULL,
  `severity` varchar(20) NOT NULL DEFAULT 'INFORMATION',
  `title` varchar(180) NOT NULL,
  `message` text,
  `payload` json DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`event_id`),
  KEY `idx_events_hospital` (`hospital_id`,`event_id`),
  KEY `idx_events_secondary_hospital` (`secondary_hospital_id`,`event_id`),
  KEY `idx_events_entity` (`entity_type`,`entity_id`),
  KEY `actor_user_id` (`actor_user_id`),
  CONSTRAINT `system_events_ibfk_1` FOREIGN KEY (`actor_user_id`) REFERENCES `users` (`user_id`) ON DELETE SET NULL,
  CONSTRAINT `system_events_ibfk_2` FOREIGN KEY (`hospital_id`) REFERENCES `hospitals` (`hospital_id`) ON DELETE SET NULL,
  CONSTRAINT `system_events_ibfk_3` FOREIGN KEY (`secondary_hospital_id`) REFERENCES `hospitals` (`hospital_id`) ON DELETE SET NULL
) ENGINE=InnoDB AUTO_INCREMENT=146 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `transfer_requests` (
  `transfer_id` varchar(100) NOT NULL,
  `patient_reference` varchar(100) NOT NULL,
  `referring_hospital_id` varchar(20) NOT NULL,
  `receiving_hospital_id` varchar(20) DEFAULT NULL,
  `department` varchar(100) NOT NULL,
  `triage_level` int DEFAULT NULL,
  `required_capabilities` json DEFAULT NULL,
  `clinical_summary` text,
  `available_capacity_at_request` int DEFAULT NULL,
  `status` varchar(64) NOT NULL,
  `decision` varchar(20) DEFAULT NULL,
  `reviewed_by` varchar(150) DEFAULT NULL,
  `review_notes` text,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `reviewed_at` datetime DEFAULT NULL,
  `coordination_started_at` datetime DEFAULT NULL,
  `completed_at` datetime DEFAULT NULL,
  `transport_status` varchar(32) DEFAULT NULL,
  `transport_assigned_at` datetime DEFAULT NULL,
  `departed_at` datetime DEFAULT NULL,
  `arrived_at` datetime DEFAULT NULL,
  `transport_notes` text,
  PRIMARY KEY (`transfer_id`),
  KEY `referring_hospital_id` (`referring_hospital_id`),
  KEY `receiving_hospital_id` (`receiving_hospital_id`),
  CONSTRAINT `transfer_requests_ibfk_1` FOREIGN KEY (`referring_hospital_id`) REFERENCES `hospitals` (`hospital_id`),
  CONSTRAINT `transfer_requests_ibfk_2` FOREIGN KEY (`receiving_hospital_id`) REFERENCES `hospitals` (`hospital_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `transfer_reviews` (
  `review_id` bigint NOT NULL AUTO_INCREMENT,
  `patient_id` int NOT NULL,
  `hospital_id` varchar(20) NOT NULL,
  `review_status` varchar(30) NOT NULL,
  `reviewed_by_user_id` int NOT NULL,
  `notes` text,
  `required_capabilities` json DEFAULT NULL,
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`review_id`),
  KEY `idx_transfer_reviews_patient` (`patient_id`,`review_id`),
  KEY `idx_transfer_reviews_hospital` (`hospital_id`,`review_status`),
  KEY `reviewed_by_user_id` (`reviewed_by_user_id`),
  CONSTRAINT `transfer_reviews_ibfk_1` FOREIGN KEY (`patient_id`) REFERENCES `patients` (`patient_id`) ON DELETE CASCADE,
  CONSTRAINT `transfer_reviews_ibfk_2` FOREIGN KEY (`hospital_id`) REFERENCES `hospitals` (`hospital_id`) ON DELETE CASCADE,
  CONSTRAINT `transfer_reviews_ibfk_3` FOREIGN KEY (`reviewed_by_user_id`) REFERENCES `users` (`user_id`) ON DELETE RESTRICT
) ENGINE=InnoDB AUTO_INCREMENT=8 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `transfer_routing_attempts` (
  `attempt_id` bigint NOT NULL AUTO_INCREMENT,
  `transfer_id` varchar(64) NOT NULL,
  `receiving_hospital_id` varchar(32) NOT NULL,
  `selected_by_user_id` bigint DEFAULT NULL,
  `selected_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `selection_notes` text,
  `attempt_status` varchar(64) NOT NULL DEFAULT 'PENDING_RECEIVING_REVIEW',
  `decision` varchar(20) DEFAULT NULL,
  `decision_notes` text,
  `reviewed_by_user_id` bigint DEFAULT NULL,
  `reviewed_at` datetime DEFAULT NULL,
  PRIMARY KEY (`attempt_id`),
  KEY `idx_transfer_routing_transfer` (`transfer_id`),
  KEY `idx_transfer_routing_hospital` (`receiving_hospital_id`),
  KEY `idx_transfer_routing_status` (`attempt_status`)
) ENGINE=InnoDB AUTO_INCREMENT=3 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `users` (
  `user_id` int NOT NULL AUTO_INCREMENT,
  `full_name` varchar(150) NOT NULL,
  `email` varchar(190) NOT NULL,
  `staff_id` varchar(80) NOT NULL,
  `password_hash` char(64) NOT NULL,
  `password_salt` char(32) NOT NULL,
  `role` varchar(60) NOT NULL DEFAULT 'NURSE_CLINICIAN',
  `hospital_id` varchar(20) DEFAULT NULL,
  `department` varchar(120) DEFAULT NULL,
  `is_active` tinyint(1) DEFAULT '1',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `account_status` varchar(30) NOT NULL DEFAULT 'ACTIVE',
  `last_login_at` datetime DEFAULT NULL,
  PRIMARY KEY (`user_id`),
  UNIQUE KEY `email` (`email`),
  UNIQUE KEY `staff_id` (`staff_id`)
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
