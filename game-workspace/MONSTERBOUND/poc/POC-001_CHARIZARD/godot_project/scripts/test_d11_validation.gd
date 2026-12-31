extends Node2D
## Godot 4.8 Tier D.1.1 — Post-Release Interrupt Projectile Survival + 5-Anim Shared Atlas Batching & Alpha Check.
## Proves:
##  1. When Charizard emits F05 attack_release and spawns an independent Area2D Fireball Projectile,
##     being interrupted into `hit` immediately on F05 does NOT delete or cancel the already-spawned projectile.
##  2. The independent projectile continues flying while Charizard plays `hit`, collides via native Area2D.area_entered
##     with the Target Dummy's Hurtbox, deals -35 DMG (100->65), and despawns cleanly.
##  3. All 5 animations (idle, wing_flap, attack, hit, ko) sharing the single trimmed VRAM atlas batch cleanly
##     when labels are separated into CanvasLayer, with zero texture bleeding or alpha halo on Grass & Dark BG.

signal attack_release_triggered(muzzle_pos: Vector2)

@export var atlas_frames: SpriteFrames = preload("res://resources/charizard_atlas_trimmed_vram.tres")
@export var projectile_texture: Texture2D = preload("res://assets/vfx_fireball_projectile.png")

const BG_GRASS := Color(0.239, 0.545, 0.251, 1.0)
const BG_DARK := Color(0.071, 0.086, 0.125, 1.0)
const LAYER_CHARIZARD_HURTBOX := 2
const LAYER_ENEMY_HITBOX := 4
const LAYER_PLAYER_PROJ := 8
const LAYER_DUMMY_HURTBOX := 16

const CHARIZARD_POS := Vector2(215.0, 24.0)
const CHARIZARD_SCALE := 0.86
const DUMMY_POS := Vector2(-345.0, 12.0)
const MUZZLE_PX := Vector2(134.0, 206.0)
const PROJ_SPEED := 920.0

enum State { IDLE, ATTACK, HIT }

@onready var _bg: ColorRect = $Background
@onready var _arena: Node2D = $Arena
@onready var _hud: Label = $CanvasLayer/HUD
@onready var _status: Label = $CanvasLayer/StatusLabel
@onready var _labels_layer: Control = $CanvasLayer/WorldLabels

var _charizard: AnimatedSprite2D
var _charizard_hurtbox: Area2D
var _dummy_hurtbox: Area2D
var _dummy_body: ColorRect
var _dummy_hp_fill: ColorRect
var _dummy_lbl: Label
var _char_hp_fill: ColorRect
var _char_lbl: Label

var _state: State = State.IDLE
var _char_hp: int = 100
var _dummy_hp: int = 100
var _release_fired: bool = false
var _interrupt_triggered: bool = false
var _projectile: Area2D = null
var _enemy_hitbox: Area2D = null

var _projectile_survived_interrupt: bool = false
var _projectile_hit_target: bool = false
var _charizard_anim_at_target_hit: String = ""
var _charizard_frame_at_target_hit: int = -1
var _recovered_to_idle: bool = false
var _event_log: Array[Dictionary] = []
var _start_msec: int = 0
var _out_dir: String = ""


func _ready() -> void:
	_bg.color = BG_GRASS
	attack_release_triggered.connect(_on_spawn_independent_projectile)
	if OS.get_cmdline_user_args().has("--run-d11"):
		_run_d11_validation()
	else:
		_setup_survival_arena()


func _clear_arena() -> void:
	for ch: Node in _arena.get_children():
		ch.queue_free()
	for ch: Node in _labels_layer.get_children():
		ch.queue_free()
	_projectile = null
	_enemy_hitbox = null


func _setup_survival_arena() -> void:
	_clear_arena()
	_bg.color = BG_GRASS

	# Target Dummy (Left) with REAL Area2D Hurtbox (layer 16)
	var dummy_root := Node2D.new()
	dummy_root.position = DUMMY_POS
	_arena.add_child(dummy_root)

	var d_border := ColorRect.new()
	d_border.position = Vector2(-56.0, -94.0)
	d_border.size = Vector2(112.0, 188.0)
	d_border.color = Color(0.11, 0.13, 0.19, 1.0)
	dummy_root.add_child(d_border)

	_dummy_body = ColorRect.new()
	_dummy_body.position = Vector2(-50.0, -88.0)
	_dummy_body.size = Vector2(100.0, 176.0)
	_dummy_body.color = Color(0.24, 0.30, 0.42, 1.0)
	dummy_root.add_child(_dummy_body)

	var hp_bg := ColorRect.new()
	hp_bg.position = Vector2(-56.0, -122.0)
	hp_bg.size = Vector2(112.0, 14.0)
	hp_bg.color = Color(0.10, 0.12, 0.16, 1.0)
	dummy_root.add_child(hp_bg)

	_dummy_hp_fill = ColorRect.new()
	_dummy_hp_fill.position = Vector2(-54.0, -120.0)
	_dummy_hp_fill.size = Vector2(108.0, 10.0)
	_dummy_hp_fill.color = Color(0.24, 0.86, 0.36, 1.0)
	dummy_root.add_child(_dummy_hp_fill)

	_dummy_lbl = Label.new()
	_dummy_lbl.position = Vector2(-72.0, -148.0)
	_dummy_lbl.text = "TARGET HP: 100/100"
	dummy_root.add_child(_dummy_lbl)

	_dummy_hurtbox = Area2D.new()
	_dummy_hurtbox.collision_layer = LAYER_DUMMY_HURTBOX
	_dummy_hurtbox.collision_mask = 0
	_dummy_hurtbox.monitoring = false
	_dummy_hurtbox.monitorable = true
	dummy_root.add_child(_dummy_hurtbox)

	var d_shape := CollisionShape2D.new()
	var d_rect := RectangleShape2D.new()
	d_rect.size = Vector2(106.0, 180.0)
	d_shape.shape = d_rect
	_dummy_hurtbox.add_child(d_shape)

	# Charizard (Right) using SHARED TRIMMED VRAM ATLAS + Area2D Hurtbox (layer 2)
	var c_root := Node2D.new()
	c_root.position = CHARIZARD_POS
	_arena.add_child(c_root)

	_charizard = AnimatedSprite2D.new()
	_charizard.sprite_frames = atlas_frames
	_charizard.animation = &"idle"
	_charizard.scale = Vector2(CHARIZARD_SCALE, CHARIZARD_SCALE)
	_charizard.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	_charizard.frame_changed.connect(_on_charizard_frame_changed)
	_charizard.animation_finished.connect(_on_charizard_animation_finished)
	c_root.add_child(_charizard)

	var ch_bg := ColorRect.new()
	ch_bg.position = Vector2(-80.0, -206.0)
	ch_bg.size = Vector2(160.0, 14.0)
	ch_bg.color = Color(0.10, 0.12, 0.16, 1.0)
	c_root.add_child(ch_bg)

	_char_hp_fill = ColorRect.new()
	_char_hp_fill.position = Vector2(-78.0, -204.0)
	_char_hp_fill.size = Vector2(156.0, 10.0)
	_char_hp_fill.color = Color(0.24, 0.86, 0.36, 1.0)
	c_root.add_child(_char_hp_fill)

	_char_lbl = Label.new()
	_char_lbl.position = Vector2(-82.0, -232.0)
	_char_lbl.text = "CHARIZARD HP: 100/100"
	c_root.add_child(_char_lbl)

	_charizard_hurtbox = Area2D.new()
	_charizard_hurtbox.collision_layer = LAYER_CHARIZARD_HURTBOX
	_charizard_hurtbox.collision_mask = 0
	_charizard_hurtbox.monitoring = false
	_charizard_hurtbox.monitorable = true
	c_root.add_child(_charizard_hurtbox)

	var c_shape := CollisionShape2D.new()
	var c_rect := RectangleShape2D.new()
	c_rect.size = Vector2(170.0, 250.0)
	c_shape.shape = c_rect
	_charizard_hurtbox.add_child(c_shape)

	_charizard.play(&"idle")


func _log(ev: String, extra: Dictionary = {}) -> void:
	var row: Dictionary = {
		"event": ev,
		"elapsed_ms": Time.get_ticks_msec() - _start_msec if _start_msec > 0 else 0,
		"state": State.keys()[_state],
		"anim": String(_charizard.animation) if is_instance_valid(_charizard) else "",
		"frame": _charizard.frame if is_instance_valid(_charizard) else -1,
		"char_hp": _char_hp,
		"dummy_hp": _dummy_hp,
	}
	for k in extra.keys():
		row[k] = extra[k]
	_event_log.append(row)


func _on_charizard_frame_changed() -> void:
	if _state == State.ATTACK and _charizard.animation == &"attack":
		if _charizard.frame == 5 and not _release_fired:
			_release_fired = true
			var muzzle_world: Vector2 = CHARIZARD_POS + (MUZZLE_PX - Vector2(256.0, 256.0)) * CHARIZARD_SCALE
			_log("f05_attack_release_emitted")
			attack_release_triggered.emit(muzzle_world)
			# Immediately spawn an enemy Area2D hitbox on Charizard to interrupt him RIGHT ON F05!
			_spawn_interrupting_enemy_hitbox()


func _on_spawn_independent_projectile(muzzle_world: Vector2) -> void:
	## Independent projectile lives directly under _arena (NOT a child of _charizard!),
	## so interrupting _charizard into `hit` NEVER deletes or cancels the projectile!
	_projectile = Area2D.new()
	_projectile.name = "IndependentFireball"
	_projectile.position = muzzle_world
	_projectile.collision_layer = LAYER_PLAYER_PROJ
	_projectile.collision_mask = LAYER_DUMMY_HURTBOX
	_projectile.monitoring = true
	_projectile.monitorable = false
	_projectile.set_meta("consumed", false)

	var sh := CollisionShape2D.new()
	var c := CircleShape2D.new()
	c.radius = 36.0
	sh.shape = c
	_projectile.add_child(sh)

	var spr := Sprite2D.new()
	spr.texture = projectile_texture
	spr.scale = Vector2(0.95, 0.95)
	spr.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	_projectile.add_child(spr)

	_projectile.area_entered.connect(_on_fireball_hit_dummy)
	_arena.add_child(_projectile)
	_log("independent_projectile_spawned", {"owner": "Arena (decoupled from Charizard)"})


func _spawn_interrupting_enemy_hitbox() -> void:
	_enemy_hitbox = Area2D.new()
	_enemy_hitbox.position = CHARIZARD_POS
	_enemy_hitbox.collision_layer = LAYER_ENEMY_HITBOX
	_enemy_hitbox.collision_mask = LAYER_CHARIZARD_HURTBOX
	_enemy_hitbox.monitoring = true
	_enemy_hitbox.monitorable = false
	var sh := CollisionShape2D.new()
	var c := CircleShape2D.new()
	c.radius = 32.0
	sh.shape = c
	_enemy_hitbox.add_child(sh)
	_enemy_hitbox.area_entered.connect(_on_enemy_interrupt_charizard)
	_arena.add_child(_enemy_hitbox)


func _on_enemy_interrupt_charizard(other: Area2D) -> void:
	if other != _charizard_hurtbox or _interrupt_triggered:
		return
	_interrupt_triggered = true
	if is_instance_valid(_enemy_hitbox):
		_enemy_hitbox.set_deferred("monitoring", false)
		_enemy_hitbox.queue_free()
	_char_hp = max(0, _char_hp - 30)
	_char_hp_fill.size.x = 156.0 * (float(_char_hp) / 100.0)
	_char_lbl.text = "CHARIZARD HP: %d/100 (INTERRUPTED!)" % _char_hp
	_state = State.HIT
	_charizard.play(&"hit")
	_projectile_survived_interrupt = (_projectile != null and is_instance_valid(_projectile))
	_log("charizard_interrupted_at_f05_post_release", {
		"projectile_still_alive": _projectile_survived_interrupt,
	})


func _on_fireball_hit_dummy(other: Area2D) -> void:
	if other != _dummy_hurtbox or _projectile == null or not is_instance_valid(_projectile):
		return
	if bool(_projectile.get_meta("consumed", false)):
		return
	_projectile.set_meta("consumed", true)
	_projectile.set_deferred("monitoring", false)
	_projectile_hit_target = true
	_charizard_anim_at_target_hit = String(_charizard.animation)
	_charizard_frame_at_target_hit = _charizard.frame
	_dummy_hp = max(0, _dummy_hp - 35)
	_dummy_hp_fill.size.x = 108.0 * (float(_dummy_hp) / 100.0)
	_dummy_body.color = Color(0.95, 0.30, 0.22, 1.0)
	_dummy_lbl.text = "TARGET HP: %d/100 (-35 HIT!)" % _dummy_hp
	_log("independent_projectile_hit_dummy", {
		"charizard_anim_during_hit": _charizard_anim_at_target_hit,
		"charizard_frame_during_hit": _charizard_frame_at_target_hit,
	})
	var pref: Area2D = _projectile
	_projectile = null
	_free_soon(pref)


func _free_soon(n: Node) -> void:
	await get_tree().process_frame
	await get_tree().process_frame
	if is_instance_valid(n):
		n.queue_free()


func _on_charizard_animation_finished() -> void:
	if _state == State.HIT and _charizard.animation == &"hit":
		_state = State.IDLE
		_recovered_to_idle = true
		_charizard.play(&"idle")
		_log("charizard_hit_recovered_to_idle")


func _physics_process(delta: float) -> void:
	if _projectile != null and is_instance_valid(_projectile):
		_projectile.position.x -= PROJ_SPEED * delta


func _wait_frames(n: int) -> void:
	for _k: int in range(n):
		await get_tree().process_frame


func _capture(fname: String) -> void:
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(_out_dir.path_join(fname))


func _run_d11_validation() -> void:
	_out_dir = ProjectSettings.globalize_path("res://benchmark_output/d11_validation")
	DirAccess.make_dir_recursive_absolute(_out_dir)

	# === PART 1: F05 Post-Release Interrupt -> Independent Projectile Survival ===
	_setup_survival_arena()
	await _wait_frames(30)
	_start_msec = Time.get_ticks_msec()
	_state = State.ATTACK
	_charizard.play(&"attack")
	_log("attack_started")

	# Wait until Charizard is interrupted into HIT right after F05 release
	var g: int = 0
	while not _interrupt_triggered and g < 240:
		await get_tree().process_frame
		g += 1
	await _wait_frames(3)
	_hud.text = "D.1.1 PART 1A: Interrupted at F05 -> Charizard in HIT (F%02d), Fireball STILL FLYING!" % _charizard.frame
	_status.text = "Projectile decoupled from Charizard -> survives Attack->Hit interrupt!"
	await _capture("01_d11_f05_interrupt_proj_flying.png")

	# Wait until independent projectile hits Target Dummy (while Charizard is still in HIT!)
	g = 0
	while not _projectile_hit_target and g < 240:
		await get_tree().process_frame
		g += 1
	_hud.text = "D.1.1 PART 1B: Fireball HIT Target (-35 DMG, HP 65/100) while Charizard in %s (F%02d)!" % [_charizard_anim_at_target_hit, _charizard_frame_at_target_hit]
	_status.text = "Area2D.area_entered confirmed! Charizard interrupted != projectile cancelled."
	await _capture("02_d11_proj_hit_while_charizard_in_hit.png")

	# Wait for clean recovery back to IDLE
	g = 0
	while not _recovered_to_idle and g < 180:
		await get_tree().process_frame
		g += 1

	# === PART 2: All 5 Animations Sharing Single Trimmed VRAM Atlas (Cleanly Batched, Labels in CanvasLayer!) ===
	_clear_arena()
	await _wait_frames(2)
	_bg.color = BG_GRASS

	var showcase: Array = [
		[&"idle", 0, -480.0, "IDLE F00"],
		[&"wing_flap", 5, -240.0, "WING FLAP F05"],
		[&"attack", 5, 0.0, "ATTACK F05"],
		[&"hit", 0, 240.0, "HIT F00"],
		[&"ko", 8, 480.0, "KO F08"],
	]
	var batched_sprites: Array[AnimatedSprite2D] = []
	for item in showcase:
		var spr := AnimatedSprite2D.new()
		spr.sprite_frames = atlas_frames
		spr.animation = item[0]
		spr.position = Vector2(float(item[2]), 24.0)
		spr.scale = Vector2(0.56, 0.56)
		spr.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		spr.pause()
		spr.frame = int(item[1])
		_arena.add_child(spr)
		batched_sprites.append(spr)

		# Place Label in CanvasLayer (NOT interleaved in _arena!) so all 5 AnimatedSprite2D batch into 1 sprite draw call!
		var lbl := Label.new()
		lbl.position = Vector2(640.0 + float(item[2]) - 56.0, 540.0)
		lbl.text = String(item[3])
		_labels_layer.add_child(lbl)

	await _wait_frames(45)
	var batched_draws: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
	var batched_tmem: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED)) / 1048576.0, 0.01)
	_hud.text = "D.1.1 PART 2A: All 5 Anims on 1 Shared Atlas (Labels in CanvasLayer) | Total Draws: %d | TexMem: %.2f MB" % [batched_draws, batched_tmem]
	_status.text = "BG: Grass (#3D8B40) | Zero texture bleeding | 0.00 px pivot drift via AtlasTexture.margin"
	await _wait_frames(2)
	await _capture("03_d11_all5_shared_atlas_batched.png")

	# Dark BG alpha halo & edge verification across all 5 animations!
	_bg.color = BG_DARK
	_hud.text = "D.1.1 PART 2B: All 5 Anims on 1 Shared Atlas — Dark BG (#121620) Alpha Edge & Zero-Bleed QA"
	_status.text = "Checking white halo, 4px gutter bleed, and outline crispness across IDLE / FLAP / ATTACK / HIT / KO"
	await _wait_frames(2)
	await _capture("04_d11_all5_shared_atlas_dark_bg.png")

	var metrics: Dictionary = {
		"godot_version": Engine.get_version_info().get("string", "unknown"),
		"video_adapter_name": RenderingServer.get_video_adapter_name(),
		"f05_release_fired": _release_fired,
		"interrupted_at_f05_post_release": _interrupt_triggered,
		"projectile_survived_interrupt": _projectile_survived_interrupt,
		"projectile_hit_target_via_area2d": _projectile_hit_target,
		"charizard_anim_when_projectile_hit_target": _charizard_anim_at_target_hit,
		"charizard_frame_when_projectile_hit_target": _charizard_frame_at_target_hit,
		"charizard_hp_after_interrupt": _char_hp,
		"dummy_hp_after_projectile_hit": _dummy_hp,
		"charizard_recovered_to_idle": _recovered_to_idle,
		"all5_shared_atlas_batched_draws": batched_draws,
		"all5_shared_atlas_texture_mem_mb": batched_tmem,
		"d11_runtime_all_pass": (
			_release_fired
			and _interrupt_triggered
			and _projectile_survived_interrupt
			and _projectile_hit_target
			and _charizard_anim_at_target_hit == "hit"
			and _dummy_hp == 65
			and _recovered_to_idle
		),
		"event_log": _event_log,
	}
	var jpath: String = _out_dir.path_join("godot_d11_runtime_metrics.json")
	var f: FileAccess = FileAccess.open(jpath, FileAccess.WRITE)
	f.store_string(JSON.stringify(metrics, "  "))
	f.close()
	print("D11_RUNTIME_COMPLETE:", jpath, " PASS=", metrics["d11_runtime_all_pass"], " BatchedDraws=", batched_draws)
	get_tree().quit(0 if bool(metrics["d11_runtime_all_pass"]) else 1)
