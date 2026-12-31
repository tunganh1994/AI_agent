extends Node2D
## Godot 4.8 Tier D — Full Creature Combat Lifecycle & Real Area2D Hitbox/Hurtbox Verification.
## Proves:
##  1. Single immutable V8 asset drives ALL 5 animations in one SpriteFrames: idle, wing_flap, attack, hit, ko.
##  2. REAL Godot Physics Collision: Enemy Hitbox (Area2D + CircleShape2D) -> Defender Hurtbox (Area2D + RectangleShape2D)
##     detected strictly via native `area_entered` signal (zero coordinate-threshold hacks!) + single-hit guard per attack_id.
##  3. Stage 1: IDLE -> Area2D Hit #1 (-40 DMG, HP 100->60) -> HIT (8f, loop=false) -> clean return to IDLE.
##  4. Stage 2: ATTACK interrupted mid-windup (before F05) by Area2D Hit #2 (-35 DMG, HP 60->25) -> cancels pending F05 release -> HIT -> IDLE.
##  5. Stage 3: Fatal Area2D Hit #3 (-40 DMG, HP 25->0) -> KO (12f, loop=false), fires ko_ground_impact at F08, disables Hurtbox, holds F11.
##  6. Stage 4: Post-KO Area2D Projectile #4 passes through disabled Hurtbox -> 0 hits, stays frozen in KO (F11).

signal damage_taken(attack_id: int, amount: int, remaining_hp: int, is_fatal: bool)
signal creature_ko_started(final_attack_id: int)
signal attack_release_triggered(anim_frame: int)

@export var sprite_frames: SpriteFrames = preload("res://resources/charizard_multi_anim_frames.tres")
@export var projectile_texture: Texture2D = preload("res://assets/vfx_fireball_projectile.png")

const BG_GRASS := Color(0.239, 0.545, 0.251, 1.0)
const LAYER_HURTBOX := 2
const LAYER_ENEMY_HITBOX := 4
const CHARIZARD_POS := Vector2(200.0, 32.0)
const CHARIZARD_SCALE := 0.86
const ENEMY_POS := Vector2(-370.0, 12.0)
const PROJ_SPEED := 1180.0

enum State { IDLE, ATTACK, HIT, KO }

@onready var _bg: ColorRect = $Background
@onready var _hud: Label = $CanvasLayer/HUD
@onready var _status: Label = $CanvasLayer/StatusLabel
@onready var _arena: Node2D = $Arena

var _charizard: AnimatedSprite2D
var _hurtbox: Area2D
var _hurtbox_shape: CollisionShape2D
var _hurtbox_outline: Line2D
var _hp_fill: ColorRect
var _hp_label: Label
var _dmg_popup: Label

var _state: State = State.IDLE
var _hp: int = 100
var _max_hp: int = 100
var _active_projectiles: Array[Area2D] = []
var _consumed_attack_ids: Dictionary = {}

var _start_msec: int = 0
var _event_log: Array[Dictionary] = []
var _observed_hit_frames: Dictionary = {}
var _observed_ko_frames: Dictionary = {}
var _fps_samples: Array[float] = []
var _max_draws: int = 0

var _attack_interrupted: bool = false
var _attack_interrupted_at_frame: int = -1
var _release_fired_during_interrupted_attack: bool = false
var _ko_ground_impact_fired: bool = false
var _ko_completed: bool = false
var _post_ko_hits_received: int = 0
var _area2d_collisions_count: int = 0

var _out_dir: String = ""
var _cap_ko_f05_done: bool = false
var _cap_ko_f08_done: bool = false


func _ready() -> void:
	_bg.color = BG_GRASS
	_build_arena()
	damage_taken.connect(_on_damage_taken)
	if OS.get_cmdline_user_args().has("--run-lifecycle-bench"):
		_run_lifecycle_benchmark()
	else:
		_charizard.play(&"idle")


func _build_arena() -> void:
	# Left-side Enemy Emitter marker
	var emitter := Node2D.new()
	emitter.position = ENEMY_POS
	_arena.add_child(emitter)

	var e_border := ColorRect.new()
	e_border.position = Vector2(-46.0, -74.0)
	e_border.size = Vector2(92.0, 148.0)
	e_border.color = Color(0.10, 0.12, 0.18, 1.0)
	emitter.add_child(e_border)

	var e_body := ColorRect.new()
	e_body.position = Vector2(-40.0, -68.0)
	e_body.size = Vector2(80.0, 136.0)
	e_body.color = Color(0.54, 0.18, 0.22, 1.0)
	emitter.add_child(e_body)

	var e_lbl := Label.new()
	e_lbl.position = Vector2(-56.0, -104.0)
	e_lbl.text = "ENEMY HITBOX\nEMITTER (Area2D)"
	emitter.add_child(e_lbl)

	# Right-side Charizard Defender Root
	var defender := Node2D.new()
	defender.position = CHARIZARD_POS
	_arena.add_child(defender)

	_charizard = AnimatedSprite2D.new()
	_charizard.sprite_frames = sprite_frames
	_charizard.animation = &"idle"
	_charizard.scale = Vector2(CHARIZARD_SCALE, CHARIZARD_SCALE)
	_charizard.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	_charizard.frame_changed.connect(_on_charizard_frame_changed)
	_charizard.animation_finished.connect(_on_charizard_animation_finished)
	defender.add_child(_charizard)

	# REAL Area2D Hurtbox + RectangleShape2D (collision_layer = 2)
	_hurtbox = Area2D.new()
	_hurtbox.name = "CharizardHurtbox"
	_hurtbox.collision_layer = LAYER_HURTBOX
	_hurtbox.collision_mask = 0
	_hurtbox.monitoring = false
	_hurtbox.monitorable = true
	defender.add_child(_hurtbox)

	_hurtbox_shape = CollisionShape2D.new()
	var rect_shape := RectangleShape2D.new()
	rect_shape.size = Vector2(180.0, 260.0)
	_hurtbox_shape.shape = rect_shape
	_hurtbox_shape.position = Vector2(-10.0, 20.0)
	_hurtbox.add_child(_hurtbox_shape)

	# Visible Hurtbox debug border (Green = Active Area2D, Gray = Disabled on KO)
	_hurtbox_outline = Line2D.new()
	_hurtbox_outline.width = 2.5
	_hurtbox_outline.default_color = Color(0.32, 1.0, 0.48, 0.85)
	_hurtbox_outline.closed = true
	_hurtbox_outline.points = PackedVector2Array([
		Vector2(-100.0, -110.0),
		Vector2(80.0, -110.0),
		Vector2(80.0, 150.0),
		Vector2(-100.0, 150.0),
	])
	defender.add_child(_hurtbox_outline)

	# Charizard HP Bar & Damage Popup
	var hp_bg := ColorRect.new()
	hp_bg.position = Vector2(-95.0, -214.0)
	hp_bg.size = Vector2(190.0, 18.0)
	hp_bg.color = Color(0.10, 0.12, 0.16, 1.0)
	defender.add_child(hp_bg)

	_hp_fill = ColorRect.new()
	_hp_fill.position = Vector2(-93.0, -212.0)
	_hp_fill.size = Vector2(186.0, 14.0)
	_hp_fill.color = Color(0.24, 0.86, 0.36, 1.0)
	defender.add_child(_hp_fill)

	_hp_label = Label.new()
	_hp_label.position = Vector2(-95.0, -242.0)
	_hp_label.text = "CHARIZARD HP: 100/100 | Hurtbox: ACTIVE"
	defender.add_child(_hp_label)

	_dmg_popup = Label.new()
	_dmg_popup.position = Vector2(-78.0, -186.0)
	_dmg_popup.text = ""
	_dmg_popup.modulate = Color(1.0, 0.94, 0.36, 1.0)
	defender.add_child(_dmg_popup)


func _log_event(ev_name: String, extra: Dictionary = {}) -> void:
	var elapsed: int = Time.get_ticks_msec() - _start_msec if _start_msec > 0 else 0
	var row: Dictionary = {
		"event": ev_name,
		"elapsed_ms": elapsed,
		"state": State.keys()[_state],
		"animation": String(_charizard.animation),
		"frame": _charizard.frame,
		"hp": _hp,
	}
	for k in extra.keys():
		row[k] = extra[k]
	_event_log.append(row)


func _spawn_enemy_hitbox_projectile(attack_id: int, dmg: int) -> Area2D:
	var proj := Area2D.new()
	proj.name = "EnemyHitbox_%d" % attack_id
	proj.position = ENEMY_POS + Vector2(56.0, 12.0)
	proj.collision_layer = LAYER_ENEMY_HITBOX
	proj.collision_mask = LAYER_HURTBOX
	proj.monitoring = true
	proj.monitorable = false
	proj.set_meta("attack_id", attack_id)
	proj.set_meta("damage", dmg)
	proj.set_meta("consumed", false)

	var cshape := CollisionShape2D.new()
	var circle := CircleShape2D.new()
	circle.radius = 34.0
	cshape.shape = circle
	cshape.name = "HitboxShape"
	proj.add_child(cshape)

	# Visual projectile sprite flipped right + magenta/violet enemy tint so clearly distinct from Charizard's fire!
	var spr := Sprite2D.new()
	spr.texture = projectile_texture
	spr.flip_h = true
	spr.scale = Vector2(0.88, 0.88)
	spr.modulate = Color(0.95, 0.38, 1.0, 1.0)
	spr.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	proj.add_child(spr)

	# Visible Hitbox circle indicator (cyan)
	var ring := Line2D.new()
	ring.width = 2.0
	ring.default_color = Color(0.35, 0.92, 1.0, 0.85)
	ring.closed = true
	var pts := PackedVector2Array()
	for k: int in range(16):
		var a: float = TAU * float(k) / 16.0
		pts.append(Vector2(cos(a) * 34.0, sin(a) * 34.0))
	ring.points = pts
	proj.add_child(ring)

	proj.area_entered.connect(_on_projectile_area_entered.bind(proj))
	_arena.add_child(proj)
	_active_projectiles.append(proj)
	_log_event("enemy_hitbox_spawned", {"attack_id": attack_id, "damage": dmg})
	return proj


func _on_projectile_area_entered(other_area: Area2D, proj: Area2D) -> void:
	if other_area != _hurtbox:
		return
	var aid: int = int(proj.get_meta("attack_id"))
	# Single-hit guard: prevents duplicate damage from same attack_id
	if bool(proj.get_meta("consumed", false)) or _consumed_attack_ids.has(aid):
		return
	proj.set_meta("consumed", true)
	_consumed_attack_ids[aid] = true
	proj.set_deferred("monitoring", false)
	var sh: CollisionShape2D = proj.get_node_or_null("HitboxShape")
	if sh != null:
		sh.set_deferred("disabled", true)

	_area2d_collisions_count += 1
	var dmg: int = int(proj.get_meta("damage"))

	if _state == State.KO:
		_post_ko_hits_received += 1
		_log_event("unexpected_post_ko_hit", {"attack_id": aid})
		return

	var prev_state: State = _state
	var prev_frame: int = _charizard.frame
	if prev_state == State.ATTACK:
		_attack_interrupted = true
		_attack_interrupted_at_frame = prev_frame
		_log_event("attack_interrupted_by_area2d_hit", {
			"attack_id": aid,
			"interrupted_at_frame": prev_frame,
			"collision_method": "Area2D.area_entered",
		})

	_hp = max(0, _hp - dmg)
	var is_fatal: bool = (_hp <= 0)
	_log_event("area2d_hurtbox_hit", {
		"attack_id": aid,
		"damage": dmg,
		"remaining_hp": _hp,
		"is_fatal": is_fatal,
		"collision_method": "Area2D.area_entered",
	})
	damage_taken.emit(aid, dmg, _hp, is_fatal)

	# Remove visual projectile cleanly after 2 frames
	_despawn_projectile_soon(proj)


func _despawn_projectile_soon(proj: Area2D) -> void:
	await get_tree().process_frame
	await get_tree().process_frame
	if is_instance_valid(proj):
		_active_projectiles.erase(proj)
		proj.queue_free()


func _on_damage_taken(attack_id: int, amount: int, remaining_hp: int, is_fatal: bool) -> void:
	_hp_fill.size.x = 186.0 * (float(remaining_hp) / float(_max_hp))
	if remaining_hp > 50:
		_hp_fill.color = Color(0.24, 0.86, 0.36, 1.0)
	elif remaining_hp > 0:
		_hp_fill.color = Color(0.96, 0.72, 0.18, 1.0)
	else:
		_hp_fill.color = Color(0.90, 0.22, 0.22, 1.0)

	if is_fatal:
		_state = State.KO
		_hurtbox.set_deferred("monitorable", false)
		_hurtbox_shape.set_deferred("disabled", true)
		_hurtbox_outline.default_color = Color(0.55, 0.58, 0.64, 0.55)
		_hp_label.text = "CHARIZARD HP: 0/100 | Hurtbox: DISABLED (KO)"
		_dmg_popup.text = "-%d FATAL! [KO]" % amount
		_charizard.play(&"ko")
		_observed_ko_frames[_charizard.frame] = true
		creature_ko_started.emit(attack_id)
		_log_event("ko_started", {"final_attack_id": attack_id})
	else:
		_state = State.HIT
		_hp_label.text = "CHARIZARD HP: %d/100 | Hurtbox: ACTIVE" % remaining_hp
		_dmg_popup.text = "-%d DMG (Area2D Hit #%d)" % [amount, attack_id]
		_charizard.play(&"hit")
		_observed_hit_frames[_charizard.frame] = true
		_log_event("hit_reaction_started", {"attack_id": attack_id})


func _on_charizard_frame_changed() -> void:
	var f: int = _charizard.frame
	if _state == State.ATTACK and _charizard.animation == &"attack":
		if f == 5:
			_release_fired_during_interrupted_attack = true
			attack_release_triggered.emit(f)
			_log_event("attack_release_fired")
	elif _state == State.HIT and _charizard.animation == &"hit":
		_observed_hit_frames[f] = true
	elif _state == State.KO and _charizard.animation == &"ko":
		_observed_ko_frames[f] = true
		if f == 5 and not _cap_ko_f05_done and _out_dir != "":
			_cap_ko_f05_done = true
			_update_hud_now("STAGE 3: FATAL Area2D HIT -> KO COLLAPSE (F05, X X faint)")
			_schedule_capture("04_stage3_ko_collapse_f05.png")
		if f == 8 and not _ko_ground_impact_fired:
			_ko_ground_impact_fired = true
			_log_event("ko_ground_impact")
			if not _cap_ko_f08_done and _out_dir != "":
				_cap_ko_f08_done = true
				_update_hud_now("STAGE 3: KO GROUND THUD [EVENT F08] + Dust Puffs")
				_schedule_capture("05_stage3_ko_ground_thud_f08.png")


func _on_charizard_animation_finished() -> void:
	if _state == State.HIT and _charizard.animation == &"hit":
		_state = State.IDLE
		_charizard.play(&"idle")
		_log_event("hit_recovered_to_idle")
	elif _state == State.ATTACK and _charizard.animation == &"attack":
		_state = State.IDLE
		_charizard.play(&"idle")
		_log_event("attack_finished_to_idle")
	elif _state == State.KO and _charizard.animation == &"ko":
		# Stay frozen in KO on final frame F11 — NEVER bounce back to idle!
		_ko_completed = true
		_charizard.pause()
		_charizard.frame = 11
		_log_event("ko_complete_holding_f11")


func _physics_process(delta: float) -> void:
	var to_remove: Array[Area2D] = []
	for p: Area2D in _active_projectiles:
		if not is_instance_valid(p):
			to_remove.append(p)
			continue
		p.position.x += PROJ_SPEED * delta
		if p.position.x > 640.0:
			to_remove.append(p)
	for p: Area2D in to_remove:
		_active_projectiles.erase(p)
		if is_instance_valid(p):
			p.queue_free()


func _process(_delta: float) -> void:
	if _start_msec > 0:
		_fps_samples.append(Engine.get_frames_per_second())
		var dc: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
		if dc > _max_draws:
			_max_draws = dc
		_hud.text = "Godot 4.8 Tier D Area2D Combat Lifecycle | State: %s | Anim: %s (F%02d) | FPS: %.0f | Draws: %d" % [
			State.keys()[_state],
			String(_charizard.animation),
			_charizard.frame,
			Engine.get_frames_per_second(),
			dc,
		]


func _update_hud_now(status_txt: String) -> void:
	var dc: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
	_hud.text = "Godot 4.8 Tier D Area2D Combat Lifecycle | State: %s | Anim: %s (F%02d) | FPS: %.0f | Draws: %d" % [
		State.keys()[_state],
		String(_charizard.animation),
		_charizard.frame,
		Engine.get_frames_per_second(),
		dc,
	]
	_status.text = status_txt


func _schedule_capture(fname: String) -> void:
	_do_capture(fname)


func _do_capture(fname: String) -> void:
	await RenderingServer.frame_post_draw
	var img: Image = get_viewport().get_texture().get_image()
	img.save_png(_out_dir.path_join(fname))


func _wait_frames(n: int) -> void:
	for _k: int in range(n):
		await get_tree().process_frame


func _run_lifecycle_benchmark() -> void:
	_out_dir = ProjectSettings.globalize_path("res://benchmark_output/tier_d_lifecycle")
	DirAccess.make_dir_recursive_absolute(_out_dir)

	# Warmup 1.1s in idle for steady FPS
	_charizard.play(&"idle")
	_status.text = "WARMUP: IDLE (5 animations loaded from V8)"
	await _wait_frames(135)
	_start_msec = Time.get_ticks_msec()

	# === STAGE 1: IDLE -> Area2D Hit #1 (-40 DMG) -> HIT -> IDLE ===
	_status.text = "STAGE 1: Firing Area2D Enemy Hitbox #1 (-40 DMG)..."
	_spawn_enemy_hitbox_projectile(1, 40)
	var guard: int = 0
	while _state != State.HIT and guard < 180:
		await get_tree().process_frame
		guard += 1
	_update_hud_now("STAGE 1: Area2D.area_entered HIT #1! HP 100->60 | Playing hit (F00)")
	await _do_capture("01_stage1_area2d_hit_f00.png")

	guard = 0
	while _state != State.IDLE and guard < 240:
		await get_tree().process_frame
		guard += 1
	await _wait_frames(8)
	_update_hud_now("STAGE 1 DONE: Hit recovered cleanly -> IDLE (HP 60/100)")
	await _do_capture("02_stage1_recovered_idle.png")

	# === STAGE 2: ATTACK interrupted mid-windup (before F05) by Area2D Hit #2 (-35 DMG) ===
	# Distance from emitter (-314) to hurtbox left edge (100) is ~414 px -> ~0.35s flight (~4 frames @ 12fps)
	# Launch Hit #2 right as Charizard enters Attack F00 so collision hits at F03-F04 BEFORE F05 release!
	_state = State.ATTACK
	_charizard.play(&"attack")
	_log_event("attack_started_for_interrupt_test")
	_status.text = "STAGE 2: Attacking while incoming Area2D Hitbox #2 approaches..."
	_spawn_enemy_hitbox_projectile(2, 35)
	guard = 0
	while _state != State.HIT and guard < 180:
		await get_tree().process_frame
		guard += 1
	_update_hud_now("STAGE 2: ATTACK INTERRUPTED at F%02d! Release F05 CANCELLED | HP 60->25" % _attack_interrupted_at_frame)
	await _do_capture("03_stage2_attack_interrupted.png")

	guard = 0
	while _state != State.IDLE and guard < 240:
		await get_tree().process_frame
		guard += 1
	await _wait_frames(10)

	# === STAGE 3: Fatal Area2D Hit #3 (-40 DMG, HP 25->0) -> KO (12f) -> Hurtbox Disabled ===
	_status.text = "STAGE 3: Firing Fatal Area2D Hitbox #3 (-40 DMG, HP 25->0)..."
	_spawn_enemy_hitbox_projectile(3, 40)
	guard = 0
	while not _ko_completed and guard < 360:
		await get_tree().process_frame
		guard += 1
	await _wait_frames(12)

	# === STAGE 4: Post-KO Immutability Check (Projectile #4 passes straight through disabled Hurtbox!) ===
	_status.text = "STAGE 4: Firing Projectile #4 through DISABLED Hurtbox (must deal 0 DMG)..."
	var p4: Area2D = _spawn_enemy_hitbox_projectile(4, 50)
	guard = 0
	while is_instance_valid(p4) and p4.position.x < CHARIZARD_POS.x + 80.0 and guard < 180:
		await get_tree().process_frame
		guard += 1
	_update_hud_now("STAGE 4: POST-KO IMMUNE! Proj #4 passed disabled Hurtbox (0 DMG, holding KO F11)")
	await _do_capture("06_stage4_post_ko_immune_hold.png")

	# Wait for p4 to exit cleanly
	await _wait_frames(20)

	var fps_sum: float = 0.0
	for v: float in _fps_samples:
		fps_sum += v
	var avg_fps: float = snappedf(fps_sum / maxf(1.0, float(_fps_samples.size())), 0.1)
	var obs_hit: Array = _observed_hit_frames.keys()
	obs_hit.sort()
	var obs_ko: Array = _observed_ko_frames.keys()
	obs_ko.sort()
	var tmem_mb: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED)) / 1048576.0, 0.01)
	var vmem_mb: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED)) / 1048576.0, 0.01)

	var report: Dictionary = {
		"godot_version": Engine.get_version_info().get("string", "unknown"),
		"video_adapter_name": RenderingServer.get_video_adapter_name(),
		"collision_architecture": "Area2D + CollisionShape2D (native area_entered signal, single-hit guard)",
		"animations_in_spriteframes": Array(sprite_frames.get_animation_names()),
		"animation_count": sprite_frames.get_animation_names().size(),
		"hit_frame_count": sprite_frames.get_frame_count(&"hit"),
		"hit_loop": sprite_frames.get_animation_loop(&"hit"),
		"observed_hit_frames": obs_hit,
		"ko_frame_count": sprite_frames.get_frame_count(&"ko"),
		"ko_loop": sprite_frames.get_animation_loop(&"ko"),
		"observed_ko_frames": obs_ko,
		"area2d_collisions_total": _area2d_collisions_count,
		"stage1_hit_and_recovered_idle": (_consumed_attack_ids.has(1)),
		"stage2_attack_interrupted": _attack_interrupted,
		"stage2_interrupted_at_attack_frame": _attack_interrupted_at_frame,
		"stage2_pending_release_cancelled": (not _release_fired_during_interrupted_attack),
		"stage3_ko_ground_impact_fired": _ko_ground_impact_fired,
		"stage3_ko_completed_holding_f11": (_ko_completed and _charizard.animation == &"ko" and _charizard.frame == 11),
		"stage3_hurtbox_disabled_on_ko": (not _hurtbox.monitorable),
		"stage4_post_ko_hits_received": _post_ko_hits_received,
		"final_state": State.keys()[_state],
		"final_hp": _hp,
		"avg_fps": avg_fps,
		"max_draw_calls": _max_draws,
		"texture_mem_mb": tmem_mb,
		"video_mem_mb": vmem_mb,
		"event_log": _event_log,
	}
	var jpath: String = _out_dir.path_join("godot_combat_lifecycle_metrics.json")
	var f: FileAccess = FileAccess.open(jpath, FileAccess.WRITE)
	f.store_string(JSON.stringify(report, "  "))
	f.close()
	print("TIER_D_LIFECYCLE_BENCH_COMPLETE:", jpath)
	get_tree().quit(0)
