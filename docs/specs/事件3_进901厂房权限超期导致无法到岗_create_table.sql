-- ============================================================================
-- 事件3「进901厂房权限超期导致无法到岗」建表语句（全量）
-- 生成依据：事件3_本体建模文档.md → 5 个 ObjectType + 5 个 LinkType
-- 数据库：MySQL 8.0 | 存储引擎：InnoDB | 字符集：utf8mb4
-- 生成日期：2026-06-22
-- ============================================================================

-- ============================================================================
-- 第一部分：ObjectType 实体表（5 张）
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 2.1  obj_AccessPermission — 厂房权限记录
-- 源表：IEEM_CONTR_AUTHORITY_APPLY901（数据中心同步，只读）
-- PropertyType 数：42（全字段覆盖数据字典）
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `ieem_contr_authority_apply901`;

CREATE TABLE `ieem_contr_authority_apply901` (
    `objuid`              VARCHAR(64)  NOT NULL COMMENT '主键，唯一标识',
    `create_user`         VARCHAR(100)     NULL COMMENT '创建人',
    `create_date`         DATETIME         NULL COMMENT '创建时间',
    `state`               VARCHAR(32)      NULL COMMENT '审批状态：0待提交/5单位审批/10涉足部位审批/13项目办审批/15保密办公室审批/20保卫室备案/25完成',
    `delete_flag`         VARCHAR(32)      NULL COMMENT '删除状态',
    `delete_user`         VARCHAR(100)     NULL COMMENT '删除人',
    `delete_date`         DATETIME         NULL COMMENT '删除时间',
    `danwei_user`         VARCHAR(100)     NULL COMMENT '单位审批人',
    `danwei_state`        VARCHAR(32)      NULL COMMENT '单位审批状态',
    `danwei_date`         DATETIME         NULL COMMENT '单位审批时间',
    `shezu_user`          VARCHAR(100)     NULL COMMENT '涉足部位审批人',
    `shezu_state`         VARCHAR(32)      NULL COMMENT '涉足部位审批状态',
    `shezu_date`          DATETIME         NULL COMMENT '涉足部位审批时间',
    `beian_user`          VARCHAR(100)     NULL COMMENT '武装保卫室备案人',
    `beian_state`         VARCHAR(32)      NULL COMMENT '武装保卫室备案状态',
    `beian_date`          DATETIME         NULL COMMENT '武装保卫室备案时间',
    `baomiban_user`       VARCHAR(100)     NULL COMMENT '保密办公室审批人',
    `baomiban_state`      VARCHAR(32)      NULL COMMENT '保密办公室审批状态',
    `baomiban_date`       DATETIME         NULL COMMENT '保密办公室审批时间',
    `type`                VARCHAR(32)      NULL COMMENT '申请类型',
    `qt_user`             VARCHAR(100)     NULL COMMENT '清退申请人',
    `qt_state`            VARCHAR(32)      NULL COMMENT '清退申请状态：5单位审批/10保卫室审批/15完成',
    `qt_date`             DATETIME         NULL COMMENT '清退申请时间',
    `qt_danwei_user`      VARCHAR(100)     NULL COMMENT '清退单位审批人',
    `qt_danwei_state`     VARCHAR(32)      NULL COMMENT '清退单位审批状态',
    `qt_danwei_date`      DATETIME         NULL COMMENT '清退单位审批时间',
    `qt_baowei_user`      VARCHAR(100)     NULL COMMENT '清退保卫室审批人',
    `qt_baowei_state`     VARCHAR(32)      NULL COMMENT '清退保卫室审批状态',
    `qt_baowei_date`      DATETIME         NULL COMMENT '清退保卫室审批时间',
    `manager_dept_uid`    VARCHAR(64)      NULL COMMENT '责任部门标识',
    `secret_dept_uid`     VARCHAR(64)      NULL COMMENT '涉足审批部门标识',
    `name`                VARCHAR(100) NOT NULL COMMENT '申请权限人姓名',
    `eid`                 VARCHAR(64)  NOT NULL COMMENT '申请权限人胸卡号/工号',
    `id_number`           VARCHAR(18)      NULL COMMENT '申请权限人身份证号',
    `end_date`            DATE         NOT NULL COMMENT '权限到期日期',
    `del_authorize_state` VARCHAR(32)      NULL COMMENT '到期删除状态',
    `del_authorize_date`  DATETIME         NULL COMMENT '到期删除时间',
    `note`                TEXT              NULL COMMENT '必要说明/备注',
    `xiangmu_user`        VARCHAR(100)     NULL COMMENT '项目办审批人',
    `xiangmu_date`        DATETIME         NULL COMMENT '项目办审批时间',
    `xiangmu_state`       VARCHAR(32)      NULL COMMENT '项目办审批状态',
    `wuliu`               TINYINT(1)       NULL COMMENT '是否包含物流门通行权限',
    PRIMARY KEY (`objuid`),
    INDEX `idx_end_date`  (`end_date`),
    INDEX `idx_name`      (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='厂房权限记录（数据中心同步，只读）';

-- ----------------------------------------------------------------------------
-- 2.2  obj_WarningRecord — 预警记录基础信息
-- 源表：evt_warning_record
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `evt_warning_record`;

CREATE TABLE `evt_warning_record` (
    `warning_id`        VARCHAR(64)  NOT NULL COMMENT '预警记录唯一标识',
    `warning_type`      VARCHAR(32)  NOT NULL COMMENT '预警类型标识',
    `building_code`     VARCHAR(32)  NOT NULL COMMENT '预警关联厂房编号',
    `trigger_time`      DATETIME     NOT NULL COMMENT '预警触发时间',
    `expire_date_range` VARCHAR(100)     NULL COMMENT '本次预警覆盖的到期日期范围',
    `affected_count`    INT              NULL COMMENT '本次预警涉及人员数量',
    `notify_status`     VARCHAR(32)      NULL COMMENT '通知发送状态：pending/sent/failed',
    `notify_time`       DATETIME         NULL COMMENT '通知发送时间',
    `process_status`    VARCHAR(32)      NULL COMMENT '预警整体处理状态：open/closed',
    `created_at`        DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '记录创建时间',
    `updated_at`        DATETIME         NULL ON UPDATE CURRENT_TIMESTAMP   COMMENT '记录更新时间',
    PRIMARY KEY (`warning_id`),
    INDEX `idx_trigger_time` (`trigger_time`),
    INDEX `idx_notify_status` (`notify_status`),
    INDEX `idx_process_status` (`process_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='预警记录主表';

-- ----------------------------------------------------------------------------
-- 2.3  obj_WarningDetail — 预警记录明细信息
-- 源表：evt_warning_record_detail
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `evt_warning_record_detail`;

CREATE TABLE `evt_warning_record_detail` (
    `detail_id`        BIGINT       NOT NULL AUTO_INCREMENT COMMENT '明细记录唯一标识',
    `warning_id`       VARCHAR(64)  NOT NULL COMMENT '关联预警主记录ID（FK → evt_warning_record）',
    `auth_objuid`      VARCHAR(64)  NOT NULL COMMENT '源权限记录唯一标识（对应源头 objuid）',
    `permission_id`    VARCHAR(64)  NOT NULL COMMENT '关联厂房权限记录ID（FK → ieem_contr_authority_apply901）',
    `threshold_id`     VARCHAR(64)  NOT NULL COMMENT '关联预警阈值ID（FK → evt_warning_threshold）',
    `eid`              VARCHAR(64)  NOT NULL COMMENT '到期人员工号/胸卡号（冗余）',
    `person_name`      VARCHAR(100) NOT NULL COMMENT '到期人员姓名（冗余）',
    `dept_name`        VARCHAR(100)     NULL COMMENT '到期人员所属部门（冗余）',
    `auth_expire_date` DATE         NOT NULL COMMENT '权限到期日期（冗余）',
    `auth_type`        VARCHAR(32)      NULL COMMENT '权限类型：新增/续期（冗余）',
    `remaining_days`   INT               NULL COMMENT '权限到期剩余天数',
    `renewal_needed`   TINYINT(1)        NULL COMMENT '是否需要续期：1=需要/0=不需要/NULL=未判断',
    `renewal_status`   VARCHAR(32)       NULL COMMENT '续期执行状态：pending/renewed/NULL=未办理',
    `handler`          VARCHAR(100)      NULL COMMENT '处理人（车间主管姓名）',
    `handler_comment`  TEXT               NULL COMMENT '处理意见/备注',
    `handled_at`       DATETIME          NULL COMMENT '主管处理时间',
    `created_at`       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '明细记录创建时间',
    PRIMARY KEY (`detail_id`),
    INDEX `idx_warning_id`    (`warning_id`),
    INDEX `idx_permission_id` (`permission_id`),
    INDEX `idx_threshold_id`  (`threshold_id`),
    INDEX `idx_eid`           (`eid`),
    INDEX `idx_auth_expire`   (`auth_expire_date`),
    INDEX `idx_renewal_status`(`renewal_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='预警记录明细信息';

-- ----------------------------------------------------------------------------
-- 2.4  obj_WorkshopSupervisor — 车间与车间主管对应关系
-- 源表：evt_workshop_supervisor
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `evt_workshop_supervisor`;

CREATE TABLE `evt_workshop_supervisor` (
    `id`               BIGINT       NOT NULL AUTO_INCREMENT COMMENT '记录唯一标识',
    `building_code`    VARCHAR(32)  NOT NULL COMMENT '厂房编号（如901）',
    `workshop_code`    VARCHAR(64)  NOT NULL COMMENT '车间唯一编码',
    `workshop_name`    VARCHAR(100) NOT NULL COMMENT '车间中文名称（如"装配车间"）',
    `role_type`        VARCHAR(32)      NULL COMMENT '通知角色类型（固定值"车间主管"）',
    `supervisor_eid`   VARCHAR(64)  NOT NULL COMMENT '车间主管员工工号/胸卡号',
    `supervisor_name`  VARCHAR(100)     NULL COMMENT '车间主管中文姓名（人工补录）',
    `supervisor_phone` VARCHAR(20)      NULL COMMENT '车间主管手机号码（人工补录）',
    `is_active`        TINYINT(1)       NULL COMMENT '该对应关系是否启用',
    `remark`           TEXT              NULL COMMENT '备注信息',
    `created_at`       DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '记录创建时间',
    `updated_at`       DATETIME         NULL ON UPDATE CURRENT_TIMESTAMP   COMMENT '记录更新时间',
    PRIMARY KEY (`id`),
    INDEX `idx_building_workshop` (`building_code`, `workshop_code`),
    INDEX `idx_supervisor_eid`    (`supervisor_eid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='车间与车间主管对应关系';

-- ----------------------------------------------------------------------------
-- 2.5  obj_WarningThreshold — 预警阈值
-- 源表：evt_warning_threshold
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `evt_warning_threshold`;

CREATE TABLE `evt_warning_threshold` (
    `threshold_id`    VARCHAR(64)  NOT NULL COMMENT '阈值配置唯一标识',
    `threshold_name`  VARCHAR(100) NOT NULL COMMENT '阈值配置名称',
    `threshold_type`  VARCHAR(32)      NULL COMMENT '阈值类型（如 PERMISSION_DAYS）',
    `threshold_value` INT               NULL COMMENT '阈值数值（如7表示提前7天预警）',
    `is_enabled`      TINYINT(1)        NULL COMMENT '该阈值配置是否启用',
    `created_at`      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '记录创建时间',
    `updated_at`      DATETIME         NULL ON UPDATE CURRENT_TIMESTAMP   COMMENT '记录更新时间',
    PRIMARY KEY (`threshold_id`),
    INDEX `idx_threshold_type` (`threshold_type`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='901厂房预警配置信息';


-- ============================================================================
-- 第二部分：LinkType 关联表（5 张）
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 3.1  link_warningForPermission — 预警明细关联厂房权限记录  (ONE_TO_MANY)
--   source: ri.obj.warning_detail  →  target: ri.obj.access_permission
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `rel_warning_for_permission`;
CREATE TABLE `rel_warning_for_permission` (
    `source_object_type_rid` VARCHAR(128) NOT NULL COMMENT '源顶点 RID',
    `target_object_type_rid` VARCHAR(128) NOT NULL COMMENT '目标顶点 RID',
    PRIMARY KEY (`source_object_type_rid`, `target_object_type_rid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='预警明细关联厂房权限记录';

-- ----------------------------------------------------------------------------
-- 3.2  link_warningForSupervisor — 预警明细关联车间主管  (MANY_TO_MANY)
--   source: ri.obj.warning_detail  →  target: ri.obj.workshop_supervisor
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `rel_warning_for_supervisor`;
CREATE TABLE `rel_warning_for_supervisor` (
    `source_object_type_rid` VARCHAR(128) NOT NULL COMMENT '源顶点 RID',
    `target_object_type_rid` VARCHAR(128) NOT NULL COMMENT '目标顶点 RID',
    PRIMARY KEY (`source_object_type_rid`, `target_object_type_rid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='预警明细关联车间主管';

-- ----------------------------------------------------------------------------
-- 3.3  link_permissionForSupervisor — 厂房权限记录关联车间主管  (MANY_TO_MANY)
--   source: ri.obj.access_permission  →  target: ri.obj.workshop_supervisor
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `rel_permission_for_supervisor`;
CREATE TABLE `rel_permission_for_supervisor` (
    `source_object_type_rid` VARCHAR(128) NOT NULL COMMENT '源顶点 RID',
    `target_object_type_rid` VARCHAR(128) NOT NULL COMMENT '目标顶点 RID',
    PRIMARY KEY (`source_object_type_rid`, `target_object_type_rid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='厂房权限记录关联车间主管';

-- ----------------------------------------------------------------------------
-- 3.4  link_thresholdForWarning — 预警阈值关联预警明细  (ONE_TO_MANY)
--   source: ri.obj.warning_threshold  →  target: ri.obj.warning_detail
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `rel_threshold_for_warning`;
CREATE TABLE `rel_threshold_for_warning` (
    `source_object_type_rid` VARCHAR(128) NOT NULL COMMENT '源顶点 RID',
    `target_object_type_rid` VARCHAR(128) NOT NULL COMMENT '目标顶点 RID',
    PRIMARY KEY (`source_object_type_rid`, `target_object_type_rid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='预警阈值关联预警明细';

-- ----------------------------------------------------------------------------
-- 3.5  link_recordHasDetail — 预警记录包含预警明细  (ONE_TO_MANY)
--   source: ri.obj.warning_record  →  target: ri.obj.warning_detail
-- ----------------------------------------------------------------------------
DROP TABLE IF EXISTS `rel_record_has_detail`;
CREATE TABLE `rel_record_has_detail` (
    `source_object_type_rid` VARCHAR(128) NOT NULL COMMENT '源顶点 RID',
    `target_object_type_rid` VARCHAR(128) NOT NULL COMMENT '目标顶点 RID',
    PRIMARY KEY (`source_object_type_rid`, `target_object_type_rid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
  COMMENT='预警记录包含预警明细';
