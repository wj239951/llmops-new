-- Agent 运维域表与运行时表（幂等）
USE `llmops_db`;

CREATE TABLE IF NOT EXISTS `ops_equipment` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `code` VARCHAR(64) NOT NULL,
  `name` VARCHAR(128) NOT NULL,
  `workshop` VARCHAR(128) NOT NULL,
  `status` VARCHAR(32) NOT NULL DEFAULT 'running',
  `running_hours` INT NOT NULL DEFAULT 0,
  `maintenance_interval_hours` INT NOT NULL DEFAULT 400,
  `last_maintenance_hours` INT NOT NULL DEFAULT 0,
  `specs` JSON NULL,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_ops_equipment_code` (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `ops_spare_parts` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `part_code` VARCHAR(64) NOT NULL,
  `name` VARCHAR(128) NOT NULL,
  `equipment_code` VARCHAR(64) NOT NULL,
  `stock_qty` INT NOT NULL DEFAULT 0,
  `min_stock_qty` INT NOT NULL DEFAULT 1,
  `unit` VARCHAR(32) NOT NULL DEFAULT '件',
  `location` VARCHAR(128) NOT NULL DEFAULT '主备件库',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_ops_spare_part_code` (`part_code`),
  KEY `idx_ops_spare_equipment` (`equipment_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `ops_work_orders` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `order_no` VARCHAR(64) NOT NULL,
  `equipment_code` VARCHAR(64) NOT NULL,
  `fault_code` VARCHAR(64) NULL,
  `title` VARCHAR(200) NOT NULL,
  `description` TEXT NOT NULL,
  `priority` VARCHAR(32) NOT NULL DEFAULT 'medium',
  `status` VARCHAR(32) NOT NULL DEFAULT 'open',
  `requested_by` VARCHAR(64) NOT NULL DEFAULT 'agent',
  `approved_by` VARCHAR(64) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_ops_work_order_no` (`order_no`),
  KEY `idx_ops_work_order_equipment` (`equipment_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `agent_checkpoints` (
  `run_id` VARCHAR(64) NOT NULL,
  `conversation_id` VARCHAR(64) NULL,
  `status` VARCHAR(32) NOT NULL DEFAULT 'running',
  `state_json` JSON NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`run_id`),
  KEY `idx_agent_cp_conv` (`conversation_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `agent_traces` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `run_id` VARCHAR(64) NOT NULL,
  `conversation_id` VARCHAR(64) NULL,
  `step_index` INT NOT NULL DEFAULT 0,
  `span_type` VARCHAR(32) NOT NULL,
  `name` VARCHAR(128) NOT NULL,
  `input_json` JSON NULL,
  `output_json` JSON NULL,
  `status` VARCHAR(32) NOT NULL DEFAULT 'ok',
  `latency_ms` INT NOT NULL DEFAULT 0,
  `tokens` INT NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_agent_trace_run` (`run_id`),
  KEY `idx_agent_trace_conv` (`conversation_id`),
  KEY `idx_agent_trace_created` (`created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

INSERT INTO `ops_equipment` (`code`, `name`, `workshop`, `status`, `running_hours`, `maintenance_interval_hours`, `last_maintenance_hours`, `specs`) VALUES
('ZX-1200', '注塑机 ZX-1200', '注塑车间一号车间', 'fault', 1480, 400, 1100, '{"clamping_force_kn":1200,"screw_diameter_mm":36,"max_shot_weight_g":260,"motor_power_kw":11,"oil_temp_range_c":"30-55","barrel_zone1_max_c":265,"min_cooling_water_lpm":8,"active_alarm":"E-021"}'),
('ZX-2600', '注塑机 ZX-2600', '注塑车间二号车间', 'running', 2150, 400, 2000, '{"clamping_force_kn":2600,"lubricant":"HT-220","hydraulic_oil":"46号抗磨液压油"}'),
('ZX-3200', '注塑机 ZX-3200', '注塑车间二号车间', 'running', 920, 400, 800, '{"clamping_force_kn":3200,"lubricant":"HT-220","hydraulic_oil":"68号抗磨液压油"}'),
('GA-55', '螺杆空压机 GA-55', '空压站', 'maintenance', 3980, 500, 3500, '{"lubricant":"GA专用46号","belt":"SPB-2360"}'),
('GA-160', '螺杆空压机 GA-160', '空压站', 'running', 1620, 500, 1200, '{"lubricant":"GA专用46号","cleaner":"碱性清洗剂"}')
ON DUPLICATE KEY UPDATE `name`=VALUES(`name`), `workshop`=VALUES(`workshop`);

INSERT INTO `ops_spare_parts` (`part_code`, `name`, `equipment_code`, `stock_qty`, `min_stock_qty`, `unit`, `location`) VALUES
('RL-2077', '链条润滑脂 RL-2077', 'ZX-1200', 6, 3, '桶', 'A区-02-01'),
('ZX12-HTR-01', '料筒加热圈（ZX-1200专用）', 'ZX-1200', 1, 3, '套', 'A区-02-04'),
('ZX12-TC-01', 'K型热电偶传感器', 'ZX-1200', 4, 2, '支', 'A区-02-05'),
('HT-220', '高温链条润滑脂 HT-220', 'ZX-2600', 5, 2, '桶', 'A区-03-01'),
('HYD-46', '46号抗磨液压油', 'ZX-1200', 12, 4, '桶', '油品库-01'),
('HYD-68', '68号抗磨液压油', 'ZX-3200', 8, 4, '桶', '油品库-02'),
('SPB-2360', '空压机传动皮带 SPB-2360', 'GA-55', 2, 2, '根', 'B区-01-03'),
('GA-OIL-46', 'GA专用46号螺杆空压机油', 'GA-160', 7, 3, '桶', '油品库-03')
ON DUPLICATE KEY UPDATE `name`=VALUES(`name`), `stock_qty`=VALUES(`stock_qty`);
