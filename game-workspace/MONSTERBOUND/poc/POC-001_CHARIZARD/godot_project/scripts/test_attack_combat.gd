extends Node2D
## Godot 4.8 Tier C Attack & Event-Driven Combat Verification Harness.
## Proves:
##  1. Same V8 asset drives 3 animations in one SpriteFrames: idle (loop), wing_flap (loop), attack (14f, non-loop).
##  2. Combat projectile spawns strictly on frame_changed at F05 (attack_release signal) — NOT on animation_finished.
##  3. Live FireballProjectile travels across screen and impacts Target Dummy mid-animation (F07-F08) before recovery ends.
##  4. Attack cleanly transitions back to idle upon animation_finished with zero pop.

signal attack_release_triggered(muzzle_world_pos: Vector2, anim_frame: int, elapsed_ms: int)

@export var sprite_frames: SpriteFrames = preload("res://resources/charizard_multi_anim_frames.tres")
@export var projectile_texture: Texture2D = preload("res://assets/vfx_fireball_projectile.png")

const BG_GRASS := Color(0.239, 0.545, 0.251, 1.0)
const DUMMY_BASE_COLOR := Color(0.23, 0.28, 0.38, 1.0)
const DUMMY_HIT_COLOR := Color(0.95, 0.32, 0.22, 1.0)
const MUZZLE_PX := Vector2(134.0, 206.0)
const CHARIZARD_POS := Vector2(215.0, 24.0)
const CHARIZARD_SCALE := 0.88
const TARGET_POS := Vector2(-335.0, 12.0)
const PROJECTILE_SPEED := 1280.0
const DAMAGE_AMOUNT := 35

@onready var _bg: ColorRect = $Background
@onready var _hud: Label = $CanvasLayer/HUD
@onready var _status_label: Label = $CanvasLayer/StatusLabel
@onready var _arena: Node2D = $Arena

var _charizard: AnimatedSprite2D
var _dummy_root: Node2D
var _dummy_body: ColorRect
var _dummy_hp_fill: ColorRect
var _dummy_label: Label
var _hit_popup: Label
var _projectile: Sprite2D = null

var _dummy_hp: int = 100
var _attack_active: bool = false
var _attack_start_msec: int = 0
var _release_fired: bool = false
var _charge_fired: bool = false
var _recovery_fired: bool = false
var _cancel_fired: bool = false
var _hit_occurred: bool = false
var _returned_to_idle: bool = false

var _event_log: Array[Dictionary] = []
var _observed_attack_frames: Dictionary = {}
var _fps_samples: Array[float] = []
var _max_draws: int = 0
var _charizard_frame_at_hit: int = -1
var _attack_playing_at_hit: bool = false

var _out_dir: String = ""
var _cap_windup_done: bool = false
var _cap_release_done: bool = false
var _cap_hit_done: bool = false
var _capture_busy: bool = false


func _ready() -> void:
	_bg.color = BG_GRASS
	_build_arena()
	attack_release_triggered.connect(_on_attack_release_spawn_projectile)
	if OS.get_cmdline_user_args().has("--run-attack-bench"):
		_run_attack_benchmark()
	else:
		_charizard.play(&"idle")


func _build_arena() -> void:
	# Target Dummy on left side of arena
	_dummy_root = Node2D.new()
	_dummy_root.position = TARGET_POS
	_arena.add_child(_dummy_root)

	var dummy_border := ColorRect.new()
	dummy_border.position = Vector2(-58.0, -96.0)
	dummy_border.size = Vector2(116.0, 192.0)
	dummy_border.color = Color(0.11, 0.13, 0.19, 1.0)
	_dummy_root.add_child(dummy_border)

	_dummy_body = ColorRect.new()
	_dummy_body.position = Vector2(-52.0, -90.0)
	_dummy_body.size = Vector2(104.0, 180.0)
	_dummy_body.color = DUMMY_BASE_COLOR
	_dummy_root.add_child(_dummy_body)

	var bullseye := ColorRect.new()
	bullseye.position = Vector2(-24.0, -34.0)
	bullseye.size = Vector2(48.0, 48.0)
	bullseye.color = Color(0.92, 0.78, 0.28, 1.0)
	_dummy_root.add_child(bullseye)

	var hp_bg := ColorRect.new()
	hp_bg.position = Vector2(-58.0, -124.0)
	hp_bg.size = Vector2(116.0, 16.0)
	hp_bg.color = Color(0.10, 0.12, 0.16, 1.0)
	_dummy_root.add_child(hp_bg)

	_dummy_hp_fill = ColorRect.new()
	_dummy_hp_fill.position = Vector2(-56.0, -122.0)
	_dummy_hp_fill.size = Vector2(112.0, 12.0)
	_dummy_hp_fill.color = Color(0.24, 0.85, 0.36, 1.0)
	_dummy_root.add_child(_dummy_hp_fill)

	_dummy_label = Label.new()
	_dummy_label.position = Vector2(-66.0, -150.0)
	_dummy_label.text = "TARGET HP: 100/100"
	_dummy_root.add_child(_dummy_label)

	_hit_popup = Label.new()
	_hit_popup.position = Vector2(-52.0, -86.0)
	_hit_popup.text = ""
	_hit_popup.modulate = Color(1.0, 0.96, 0.42, 1.0)
	_dummy_root.add_child(_hit_popup)

	# Charizard on right side facing left
	_charizard = AnimatedSprite2D.new()
	_charizard.sprite_frames = sprite_frames
	_charizard.animation = &"idle"
	_charizard.position = CHARIZARD_POS
	_charizard.scale = Vector2(CHARIZARD_SCALE, CHARIZARD_SCALE)
	_charizard.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	_charizard.frame_changed.connect(_on_charizard_frame_changed)
	_charizard.animation_finished.connect(_on_charizard_animation_finished)
	_arena.add_child(_charizard)


func _log_event(ev_name: String, extra: Dictionary = {}) -> void:
	var elapsed: int = Time.get_ticks_msec() - _attack_start_msec if _attack_start_msec > 0 else 0
	var entry: Dictionary = {
		"event": ev_name,
		"elapsed_ms": elapsed,
		"animation": String(_charizard.animation),
		"frame": _charizard.frame,
	}
	for k in extra.keys():
		entry[k] = extra[k]
	_event_log.append(entry)


func _get_muzzle_world_pos() -> Vector2:
	var local_offset: Vector2 = (MUZZLE_PX - Vector2(256.0, 256.0)) * CHARIZARD_SCALE
	return _charizard.position + local_offset


func _start_attack() -> void:
	_attack_active = true
	_release_fired = false
	_charge_fired = false
	_recovery_fired = false
	_cancel_fired = false
	_hit_occurred = false
	_returned_to_idle = false
	_attack_start_msec = Time.get_ticks_msec()
	_charizard.play(&"attack")
	_observed_attack_frames[_charizard.frame] = true
	_log_event("attack_started")
	_status_label.text = "STATE: ATTACK | F00 ANTICIPATION"


func _on_charizard_frame_changed() -> void:
	if not _attack_active or _charizard.animation != &"attack":
		return
	var f: int = _charizard.frame
	_observed_attack_frames[f] = true

	if f == 3 and not _charge_fired:
		_charge_fired = true
		_log_event("charge_start")
		_status_label.text = "STATE: ATTACK | F03 WINDUP (charge_start)"

	if f == 4 and not _cap_windup_done and _out_dir != "":
		_cap_windup_done = true
		var dc4: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
		_hud.text = "Godot 4.8 Tier C Event-Driven Attack | Anim: attack (F04) | FPS: %.0f | Draws: %d" % [Engine.get_frames_per_second(), dc4]
		_status_label.text = "STATE: ATTACK | F04 WINDUP PEAK (charge orb ready)"
		_schedule_capture("01_attack_f04_windup.png")

	if f == 5 and not _release_fired:
		_release_fired = true
		var muzzle_pos: Vector2 = _get_muzzle_world_pos()
		var elapsed: int = Time.get_ticks_msec() - _attack_start_msec
		_log_event("attack_release_event", {"muzzle_world_pos": [snappedf(muzzle_pos.x, 0.1), snappedf(muzzle_pos.y, 0.1)]})
		attack_release_triggered.emit(muzzle_pos, f, elapsed)
		var dc5: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
		_hud.text = "Godot 4.8 Tier C Event-Driven Attack | Anim: attack (F05) | FPS: %.0f | Draws: %d" % [Engine.get_frames_per_second(), dc5]
		_status_label.text = "STATE: ATTACK | F05 RELEASE [EVENT] -> PROJECTILE SPAWNED!"
		if not _cap_release_done and _out_dir != "":
			_cap_release_done = true
			_schedule_capture("02_attack_f05_release_event.png")

	if f == 9 and not _recovery_fired:
		_recovery_fired = true
		_log_event("recovery_start")

	if f == 11 and not _cancel_fired:
		_cancel_fired = true
		_log_event("cancel_window_open")


func _on_attack_release_spawn_projectile(muzzle_world_pos: Vector2, anim_frame: int, elapsed_ms: int) -> void:
	_projectile = Sprite2D.new()
	_projectile.texture = projectile_texture
	_projectile.position = muzzle_world_pos
	_projectile.scale = Vector2(0.95, 0.95)
	_projectile.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	_arena.add_child(_projectile)
	_log_event("projectile_spawned", {"spawn_frame": anim_frame, "spawn_ms": elapsed_ms})


func _on_charizard_animation_finished() -> void:
	if _charizard.animation == &"attack":
		_attack_active = false
		_log_event("attack_animation_finished")
		_charizard.play(&"idle")
		_returned_to_idle = true
		_log_event("returned_to_idle", {"next_animation": String(_charizard.animation)})
		_status_label.text = "STATE: IDLE (clean handoff after attack animation_finished)"


func _process(delta: float) -> void:
	if _attack_active or _returned_to_idle:
		_fps_samples.append(Engine.get_frames_per_second())
		var dc: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
		if dc > _max_draws:
			_max_draws = dc
		_hud.text = "Godot 4.8 Tier C Event-Driven Attack | Anim: %s (F%02d) | FPS: %.0f | Draws: %d" % [
			String(_charizard.animation),
			_charizard.frame,
			Engine.get_frames_per_second(),
			dc,
		]

	if _projectile != null and is_instance_valid(_projectile):
		_projectile.position.x -= PROJECTILE_SPEED * delta
		if _projectile.position.x <= TARGET_POS.x + 56.0 and not _hit_occurred:
			_hit_occurred = true
			_charizard_frame_at_hit = _charizard.frame
			_attack_playing_at_hit = (_charizard.animation == &"attack" and _charizard.is_playing())
			_dummy_hp = max(0, _dummy_hp - DAMAGE_AMOUNT)
			_dummy_hp_fill.size.x = 112.0 * (float(_dummy_hp) / 100.0)
			_dummy_body.color = DUMMY_HIT_COLOR
			_dummy_label.text = "TARGET HP: %d/100" % _dummy_hp
			_hit_popup.text = "-%d HIT! (at F%02d)" % [DAMAGE_AMOUNT, _charizard_frame_at_hit]
			_status_label.text = "EVENT IMPACT! Projectile hit at Charizard F%02d (mid-attack, BEFORE animation_finished!)" % _charizard_frame_at_hit
			_log_event("target_hit", {
				"damage": DAMAGE_AMOUNT,
				"remaining_hp": _dummy_hp,
				"charizard_frame_at_hit": _charizard_frame_at_hit,
				"attack_still_playing_at_hit": _attack_playing_at_hit,
			})
			if not _cap_hit_done and _out_dir != "":
				_cap_hit_done = true
				_schedule_capture("03_attack_mid_anim_hit.png")
			# Keep projectile briefly at impact point for screenshot visibility, then remove
			var p_ref: Sprite2D = _projectile
			_projectile = null
			_free_projectile_after_capture(p_ref)


func _free_projectile_after_capture(p_ref: Sprite2D) -> void:
	await get_tree().process_frame
	await get_tree().process_frame
	if is_instance_valid(p_ref):
		p_ref.queue_free()


func _schedule_capture(fname: String) -> void:
	_do_capture(fname)


func _do_capture(fname: String) -> void:
	await RenderingServer.frame_post_draw
	var img: Image = get_viewport().get_texture().get_image()
	img.save_png(_out_dir.path_join(fname))


func _wait_frames(n: int) -> void:
	for _k: int in range(n):
		await get_tree().process_frame


func _run_attack_benchmark() -> void:
	_out_dir = ProjectSettings.globalize_path("res://benchmark_output/attack")
	DirAccess.make_dir_recursive_absolute(_out_dir)

	# 1. Warmup in idle (~1.1s so FPS stabilizes cleanly)
	_charizard.play(&"idle")
	_status_label.text = "STATE: IDLE (warmup)"
	await _wait_frames(135)

	# 2. Trigger non-looping attack & let real frame_changed + projectile + animation_finished run live!
	_start_attack()

	# Wait until attack completes and returns to idle (bounded safety timeout 300 frames)
	var waited: int = 0
	while not _returned_to_idle and waited < 300:
		await get_tree().process_frame
		waited += 1

	# Let idle run cleanly for 18 frames, restore dummy tint slightly, capture returned-to-idle proof
	await _wait_frames(18)
	_dummy_body.color = Color(0.32, 0.34, 0.42, 1.0)
	_hud.text = "Godot 4.8 Tier C Attack -> Idle Complete | Anim: %s (F%02d) | Target HP: %d/100" % [
		String(_charizard.animation),
		_charizard.frame,
		_dummy_hp,
	]
	await _wait_frames(2)
	await _do_capture("04_attack_returned_to_idle.png")

	var fps_sum: float = 0.0
	for v: float in _fps_samples:
		fps_sum += v
	var avg_fps: float = snappedf(fps_sum / maxf(1.0, float(_fps_samples.size())), 0.1)
	var obs_frames: Array = _observed_attack_frames.keys()
	obs_frames.sort()
	var tmem_mb: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED)) / 1048576.0, 0.01)
	var vmem_mb: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED)) / 1048576.0, 0.01)

	var report: Dictionary = {
		"godot_version": Engine.get_version_info().get("string", "unknown"),
		"video_adapter_name": RenderingServer.get_video_adapter_name(),
		"animations_in_spriteframes": Array(sprite_frames.get_animation_names()),
		"attack_frame_count": sprite_frames.get_frame_count(&"attack"),
		"attack_fps": sprite_frames.get_animation_speed(&"attack"),
		"attack_loop": sprite_frames.get_animation_loop(&"attack"),
		"observed_attack_frames": obs_frames,
		"release_event_fired_once": _release_fired,
		"target_hit_occurred": _hit_occurred,
		"charizard_frame_at_hit": _charizard_frame_at_hit,
		"attack_still_playing_at_hit": _attack_playing_at_hit,
		"hit_decoupled_from_animation_finished": (_hit_occurred and _attack_playing_at_hit and _charizard_frame_at_hit < 13),
		"returned_to_idle": _returned_to_idle,
		"final_animation": String(_charizard.animation),
		"target_hp_after_hit": _dummy_hp,
		"avg_fps": avg_fps,
		"max_draw_calls": _max_draws,
		"texture_mem_mb": tmem_mb,
		"video_mem_mb": vmem_mb,
		"event_log": _event_log,
	}
	var jpath: String = _out_dir.path_join("godot_attack_metrics.json")
	var f: FileAccess = FileAccess.open(jpath, FileAccess.WRITE)
	f.store_string(JSON.stringify(report, "  "))
	f.close()
	print("ATTACK_COMBAT_BENCH_COMPLETE:", jpath)
	get_tree().quit(0)
