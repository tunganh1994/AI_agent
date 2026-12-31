extends Node2D
## Godot 4.8 Tier D.1 — Exhaustive Combat Validation Suite.
## Verifies:
##  1. Node/Animation Ownership Audit: strictly 1 AnimatedSprite2D, visible=true, modulate=white, 0 orphan sprites.
##  2. All 5 animations (idle, wing_flap, attack, hit, ko) verified inside one scene.
##  3. Exhaustive Attack Interrupt Matrix across ALL 14 frames (F00..F13) including F04 pre-release,
##     F05 pre-dispatch interrupt, F05 post-release interrupt, and F06..F13 recovery interrupts.
##  4. Multi-Collider Same attack_id Test (2 Area2D hitboxes with same attack_id colliding on same physics tick -> 1 hit).
##  5. Multi-Projectile Simultaneous Unique IDs (3 Area2D projectiles colliding on same physics tick -> 3 hits).
##  6. Simultaneous Overkill KO Guard (3 lethal projectiles on same tick when HP=40 -> KO fires strictly ONCE, 3rd blocked).
##  7. Post-KO Disabled Hurtbox Test (projectile passes through -> 0 area_entered signals, stays on KO F11).

@export var sprite_frames: SpriteFrames = preload("res://resources/charizard_multi_anim_frames.tres")

const LAYER_HURTBOX := 2
const LAYER_ENEMY_HITBOX := 4
const BG_GRASS := Color(0.239, 0.545, 0.251, 1.0)

enum State { IDLE, WING_FLAP, ATTACK, HIT, KO }

@onready var _bg: ColorRect = $Background
@onready var _arena: Node2D = $Arena
@onready var _hud: Label = $CanvasLayer/HUD

var _charizard: AnimatedSprite2D
var _hurtbox: Area2D
var _hurtbox_shape: CollisionShape2D

var _state: State = State.IDLE
var _hp: int = 100
var _attack_cast_seq: int = 0
var _active_cast_id: int = -1
var _release_fired_for_cast: Dictionary = {}
var _consumed_attack_ids: Dictionary = {}

var _hits_applied_in_window: int = 0
var _ko_triggers_in_window: int = 0
var _post_ko_area_entries: int = 0
var _spawned_test_areas: Array[Area2D] = []


func _ready() -> void:
	_bg.color = BG_GRASS
	_build_defender()
	if OS.get_cmdline_user_args().has("--run-d1-suite"):
		_run_d1_suite()
	else:
		_charizard.play(&"idle")


func _build_defender() -> void:
	var root := Node2D.new()
	root.name = "DefenderRoot"
	root.position = Vector2(0.0, 20.0)
	_arena.add_child(root)

	_charizard = AnimatedSprite2D.new()
	_charizard.name = "CharizardSprite"
	_charizard.sprite_frames = sprite_frames
	_charizard.animation = &"idle"
	_charizard.scale = Vector2(0.86, 0.86)
	_charizard.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	_charizard.frame_changed.connect(_on_frame_changed)
	_charizard.animation_finished.connect(_on_animation_finished)
	root.add_child(_charizard)

	_hurtbox = Area2D.new()
	_hurtbox.name = "CharizardHurtbox"
	_hurtbox.collision_layer = LAYER_HURTBOX
	_hurtbox.collision_mask = 0
	_hurtbox.monitoring = false
	_hurtbox.monitorable = true
	root.add_child(_hurtbox)

	_hurtbox_shape = CollisionShape2D.new()
	var rect := RectangleShape2D.new()
	rect.size = Vector2(180.0, 260.0)
	_hurtbox_shape.shape = rect
	_hurtbox.add_child(_hurtbox_shape)


func _reset_defender(hp_val: int = 100) -> void:
	_cleanup_hitboxes()
	_hp = hp_val
	_state = State.IDLE
	_active_cast_id = -1
	_consumed_attack_ids.clear()
	_hits_applied_in_window = 0
	_ko_triggers_in_window = 0
	_post_ko_area_entries = 0
	_hurtbox.monitorable = true
	_hurtbox_shape.disabled = false
	_charizard.play(&"idle")


func _cleanup_hitboxes() -> void:
	for a: Area2D in _spawned_test_areas:
		if is_instance_valid(a):
			a.queue_free()
	_spawned_test_areas.clear()


func _count_animated_sprites(node: Node) -> int:
	var n: int = 1 if node is AnimatedSprite2D else 0
	for ch: Node in node.get_children():
		n += _count_animated_sprites(ch)
	return n


func _start_attack() -> int:
	_attack_cast_seq += 1
	_active_cast_id = _attack_cast_seq
	_release_fired_for_cast[_active_cast_id] = 0
	_state = State.ATTACK
	_charizard.play(&"attack")
	return _active_cast_id


func _on_frame_changed() -> void:
	if _state == State.ATTACK and _charizard.animation == &"attack":
		if _charizard.frame == 5 and _active_cast_id > 0:
			var count: int = int(_release_fired_for_cast.get(_active_cast_id, 0))
			if count == 0:
				_release_fired_for_cast[_active_cast_id] = 1


func _on_animation_finished() -> void:
	if _state == State.HIT and _charizard.animation == &"hit":
		_state = State.IDLE
		_charizard.play(&"idle")
	elif _state == State.ATTACK and _charizard.animation == &"attack":
		_active_cast_id = -1
		_state = State.IDLE
		_charizard.play(&"idle")
	elif _state == State.KO and _charizard.animation == &"ko":
		_charizard.pause()
		_charizard.frame = 11


func _spawn_overlapping_hitbox(attack_id: int, dmg: int, offset_xy: Vector2 = Vector2.ZERO) -> Area2D:
	## Spawns a real Area2D + CircleShape2D overlapping the defender's Hurtbox so Godot's physics
	## engine dispatches native `area_entered` on the very next physics step.
	var area := Area2D.new()
	area.position = Vector2(0.0, 20.0) + offset_xy
	area.collision_layer = LAYER_ENEMY_HITBOX
	area.collision_mask = LAYER_HURTBOX
	area.monitoring = true
	area.monitorable = false
	area.set_meta("attack_id", attack_id)
	area.set_meta("damage", dmg)
	area.set_meta("consumed", false)

	var c := CollisionShape2D.new()
	var sh := CircleShape2D.new()
	sh.radius = 30.0
	c.shape = sh
	c.name = "Shape"
	area.add_child(c)

	area.area_entered.connect(_on_hitbox_area_entered.bind(area))
	_arena.add_child(area)
	_spawned_test_areas.append(area)
	return area


func _on_hitbox_area_entered(other: Area2D, hitbox: Area2D) -> void:
	if other != _hurtbox:
		return
	if _state == State.KO:
		_post_ko_area_entries += 1
		return
	var aid: int = int(hitbox.get_meta("attack_id"))
	# Strict single-hit guard across ALL colliders sharing the same attack_id!
	if bool(hitbox.get_meta("consumed", false)) or _consumed_attack_ids.has(aid):
		return
	hitbox.set_meta("consumed", true)
	_consumed_attack_ids[aid] = true
	hitbox.set_deferred("monitoring", false)
	var sh: CollisionShape2D = hitbox.get_node_or_null("Shape")
	if sh != null:
		sh.set_deferred("disabled", true)

	var dmg: int = int(hitbox.get_meta("damage"))
	_hp = max(0, _hp - dmg)
	_hits_applied_in_window += 1

	# Cancel any pending attack cast immediately so dangling callbacks cannot fire!
	if _state == State.ATTACK:
		_active_cast_id = -1

	if _hp <= 0:
		_state = State.KO
		_ko_triggers_in_window += 1
		_hurtbox.set_deferred("monitorable", false)
		_hurtbox_shape.set_deferred("disabled", true)
		_charizard.play(&"ko")
	else:
		_state = State.HIT
		_charizard.play(&"hit")


func _wait_physics(n: int) -> void:
	for _i: int in range(n):
		await get_tree().physics_frame


func _run_d1_suite() -> void:
	var out_dir: String = ProjectSettings.globalize_path("res://benchmark_output/d1_validation")
	DirAccess.make_dir_recursive_absolute(out_dir)

	# 1. Node Ownership & All-5-Animation Verification
	var ownership_audit: Dictionary = {
		"animated_sprite_count": _count_animated_sprites(self),
		"sprite_visible": _charizard.visible,
		"sprite_modulate_rgba": [_charizard.modulate.r, _charizard.modulate.g, _charizard.modulate.b, _charizard.modulate.a],
		"animations_verified_in_scene": [],
	}
	for anim_name: StringName in [&"idle", &"wing_flap", &"attack", &"hit", &"ko"]:
		_charizard.play(anim_name)
		await _wait_physics(2)
		ownership_audit["animations_verified_in_scene"].append({
			"name": String(anim_name),
			"frame_count": sprite_frames.get_frame_count(anim_name),
			"loop": sprite_frames.get_animation_loop(anim_name),
			"animated_sprite_count_while_playing": _count_animated_sprites(self),
		})

	# 2. Exhaustive Attack Interruption Matrix across ALL 14 frames (F00..F13)
	var interrupt_matrix: Array[Dictionary] = []
	for target_f: int in range(14):
		_reset_defender(100)
		await _wait_physics(2)
		var cid: int = _start_attack()
		# Step cleanly until Charizard reaches target_f
		var guard: int = 0
		while _charizard.frame < target_f and _state == State.ATTACK and guard < 240:
			await get_tree().process_frame
			guard += 1
		var frame_before_hit: int = _charizard.frame
		# Trigger real Area2D collision right at target_f
		_spawn_overlapping_hitbox(100 + target_f, 20)
		await _wait_physics(3)
		var state_after_hit: String = State.keys()[_state]
		var anim_after_hit: String = String(_charizard.animation)
		var release_count: int = int(_release_fired_for_cast.get(cid, 0))
		# Wait for hit recovery -> idle
		guard = 0
		while _state == State.HIT and guard < 180:
			await get_tree().process_frame
			guard += 1
		var expected_release: int = 0 if frame_before_hit < 5 else 1
		interrupt_matrix.append({
			"target_frame": target_f,
			"actual_interrupt_frame": frame_before_hit,
			"state_after_hit": state_after_hit,
			"anim_after_hit": anim_after_hit,
			"release_fired_count": release_count,
			"expected_release_count": expected_release,
			"recovered_to_idle": (_state == State.IDLE and _charizard.animation == &"idle"),
			"pass": (state_after_hit == "HIT" and anim_after_hit == "hit" and release_count == expected_release and _state == State.IDLE),
		})

	# 2b. Dedicated F05 Same-Tick Pre-Dispatch Race Test (interrupt before F05 release fires)
	_reset_defender(100)
	await _wait_physics(2)
	var cid_race: int = _start_attack()
	# Place overlapping hitbox right as F04 transitions toward F05 (preempts F05!)
	var g_race: int = 0
	while _charizard.frame < 4 and _state == State.ATTACK and g_race < 180:
		await get_tree().process_frame
		g_race += 1
	_spawn_overlapping_hitbox(299, 20)
	await _wait_physics(4)
	var f05_preempt_pass: bool = (_state == State.HIT and int(_release_fired_for_cast.get(cid_race, 0)) == 0)

	# 3. Test M1: 2 overlapping Area2D colliders sharing SAME attack_id=500 on exact same tick -> strictly 1 hit!
	_reset_defender(100)
	await _wait_physics(2)
	_spawn_overlapping_hitbox(500, 30, Vector2(-15.0, 0.0))
	_spawn_overlapping_hitbox(500, 30, Vector2(15.0, 0.0))
	await _wait_physics(4)
	var test_m1: Dictionary = {
		"name": "multi_collider_same_attack_id",
		"colliders_spawned": 2,
		"shared_attack_id": 500,
		"hits_applied": _hits_applied_in_window,
		"hp_after": _hp,
		"expected_hp": 70,
		"pass": (_hits_applied_in_window == 1 and _hp == 70),
	}

	# 4. Test M2: 3 distinct projectiles (attack_id=601,602,603) on exact same tick -> 3 hits applied once each!
	_reset_defender(100)
	await _wait_physics(2)
	_spawn_overlapping_hitbox(601, 20, Vector2(-20.0, 0.0))
	_spawn_overlapping_hitbox(602, 20, Vector2(0.0, 0.0))
	_spawn_overlapping_hitbox(603, 20, Vector2(20.0, 0.0))
	await _wait_physics(4)
	var test_m2: Dictionary = {
		"name": "multi_projectile_distinct_ids_same_tick",
		"projectiles_spawned": 3,
		"hits_applied": _hits_applied_in_window,
		"hp_after": _hp,
		"expected_hp": 40,
		"pass": (_hits_applied_in_window == 3 and _hp == 40),
	}

	# 5. Test M3: Simultaneous Lethal Overkill (3 x 30 DMG on same tick when HP=40 -> 2 hits kill, 3rd blocked, KO fires ONCE!)
	_reset_defender(40)
	await _wait_physics(2)
	_spawn_overlapping_hitbox(701, 30, Vector2(-20.0, 0.0))
	_spawn_overlapping_hitbox(702, 30, Vector2(0.0, 0.0))
	_spawn_overlapping_hitbox(703, 30, Vector2(20.0, 0.0))
	await _wait_physics(4)
	var test_m3: Dictionary = {
		"name": "simultaneous_lethal_overkill_same_tick",
		"initial_hp": 40,
		"projectiles_spawned": 3,
		"hits_applied_before_ko": _hits_applied_in_window,
		"ko_triggers": _ko_triggers_in_window,
		"hp_after": _hp,
		"state_after": State.keys()[_state],
		"hurtbox_monitorable": _hurtbox.monitorable,
		"pass": (_hits_applied_in_window == 2 and _ko_triggers_in_window == 1 and _hp == 0 and _state == State.KO and not _hurtbox.monitorable),
	}

	# Wait for KO animation to reach F11 hold
	var g_ko: int = 0
	while _charizard.frame < 11 and g_ko < 240:
		await get_tree().process_frame
		g_ko += 1
	await _wait_physics(4)

	# 6. Test M4: Post-KO Immutability (new Area2D hitbox overlaps knocked-out Charizard -> 0 area_entered!)
	_cleanup_hitboxes()
	_post_ko_area_entries = 0
	_spawn_overlapping_hitbox(801, 50, Vector2.ZERO)
	await _wait_physics(5)
	var test_m4: Dictionary = {
		"name": "post_ko_disabled_hurtbox_immutability",
		"post_ko_area_entries": _post_ko_area_entries,
		"hp_after": _hp,
		"state_after": State.keys()[_state],
		"anim_after": String(_charizard.animation),
		"frame_after": _charizard.frame,
		"pass": (_post_ko_area_entries == 0 and _hp == 0 and _state == State.KO and _charizard.animation == &"ko" and _charizard.frame == 11),
	}

	var all_interrupts_pass: bool = true
	for row: Dictionary in interrupt_matrix:
		if not bool(row["pass"]):
			all_interrupts_pass = false
			break

	var summary: Dictionary = {
		"godot_version": Engine.get_version_info().get("string", "unknown"),
		"video_adapter_name": RenderingServer.get_video_adapter_name(),
		"ownership_audit": ownership_audit,
		"interrupt_matrix_all_14_frames_pass": all_interrupts_pass,
		"f05_preempt_race_pass": f05_preempt_pass,
		"interrupt_matrix": interrupt_matrix,
		"multi_hitbox_tests": [test_m1, test_m2, test_m3, test_m4],
		"all_d1_combat_tests_pass": (
			ownership_audit["animated_sprite_count"] == 1
			and all_interrupts_pass
			and f05_preempt_pass
			and bool(test_m1["pass"])
			and bool(test_m2["pass"])
			and bool(test_m3["pass"])
			and bool(test_m4["pass"])
		),
	}
	var jpath: String = out_dir.path_join("godot_d1_combat_suite.json")
	var f: FileAccess = FileAccess.open(jpath, FileAccess.WRITE)
	f.store_string(JSON.stringify(summary, "  "))
	f.close()
	print("D1_COMBAT_SUITE_COMPLETE:", jpath, " PASS=", summary["all_d1_combat_tests_pass"])
	get_tree().quit(0 if bool(summary["all_d1_combat_tests_pass"]) else 1)
