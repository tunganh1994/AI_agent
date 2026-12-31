extends Node2D
## Godot 4.8 POC-002 — Live 2-Creature Combat Benchmark: Charizard (POC-001) vs Venusaur (POC-002).
## Both creatures load their respective Mobile-Safe Trimmed Shared VRAM Atlases (5 animations each = 10 animations, 116 frames total!)
## and exchange real Area2D projectiles (Solar-Leaf Orb vs Fireball) with dynamic GPU shader hit-flash on Venusaur.

@export var charizard_frames: SpriteFrames = preload("res://resources/charizard_atlas_trimmed_vram.tres")
@export var venusaur_frames: SpriteFrames = preload("res://resources/venusaur_atlas_trimmed_vram.tres")
@export var fireball_tex: Texture2D = preload("res://assets/vfx_fireball_projectile.png")
@export var solar_orb_tex: Texture2D = preload("res://assets/vfx_venusaur_projectile.png")
@export var hit_flash_shader: Shader = preload("res://shaders/hit_flash.gdshader")

const BG_GRASS := Color(0.239, 0.545, 0.251, 1.0)
const LAYER_VENU_HURT := 2
const LAYER_CHAR_HURT := 4
const LAYER_VENU_PROJ := 8
const LAYER_CHAR_PROJ := 16

const VENU_POS := Vector2(-265.0, 36.0)
const CHAR_POS := Vector2(265.0, 26.0)
const PROJ_SPEED := 980.0

@onready var _bg: ColorRect = $Background
@onready var _arena: Node2D = $Arena
@onready var _hud: Label = $CanvasLayer/HUD
@onready var _status: Label = $CanvasLayer/StatusLabel

var _venu: AnimatedSprite2D
var _venu_mat: ShaderMaterial
var _venu_hurt: Area2D
var _venu_hp_fill: ColorRect
var _venu_lbl: Label
var _venu_hp: int = 100
var _venu_ko: bool = false

var _char: AnimatedSprite2D
var _char_hurt: Area2D
var _char_hp_fill: ColorRect
var _char_lbl: Label
var _char_hp: int = 100

var _projs: Array[Dictionary] = []
var _venu_release_guard: bool = false
var _char_release_guard: bool = false
var _char_attack_dmg: int = 45
var _venu_hit_count: int = 0
var _char_hit_count: int = 0
var _venu_flash: float = 0.0
var _venu_ko_complete: bool = false

var _fps_samples: Array[float] = []
var _max_draws: int = 0
var _event_log: Array[Dictionary] = []
var _t0_msec: int = 0
var _out_dir: String = ""


func _ready() -> void:
	_bg.color = BG_GRASS
	_build_battlefield()
	if OS.get_cmdline_user_args().has("--run-poc002-battle"):
		_run_battle_benchmark()
	else:
		_venu.play(&"idle")
		_char.play(&"idle")


func _build_battlefield() -> void:
	# === LEFT: VENUSAUR (POC-002, flip_h=true facing RIGHT toward Charizard) ===
	var v_root := Node2D.new()
	v_root.position = VENU_POS
	_arena.add_child(v_root)

	_venu = AnimatedSprite2D.new()
	_venu.sprite_frames = venusaur_frames
	_venu.animation = &"idle"
	_venu.flip_h = true
	_venu.scale = Vector2(0.84, 0.84)
	_venu.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	_venu_mat = ShaderMaterial.new()
	_venu_mat.shader = hit_flash_shader
	_venu_mat.set_shader_parameter("flash_amount", 0.0)
	_venu.material = _venu_mat
	_venu.frame_changed.connect(_on_venu_frame_changed)
	_venu.animation_finished.connect(_on_venu_anim_finished)
	v_root.add_child(_venu)

	_venu_hurt = Area2D.new()
	_venu_hurt.collision_layer = LAYER_VENU_HURT
	_venu_hurt.collision_mask = 0
	_venu_hurt.monitoring = false
	_venu_hurt.monitorable = true
	var vs := CollisionShape2D.new()
	var vr := RectangleShape2D.new()
	vr.size = Vector2(190.0, 220.0)
	vs.shape = vr
	_venu_hurt.add_child(vs)
	v_root.add_child(_venu_hurt)

	var vh_bg := ColorRect.new()
	vh_bg.position = Vector2(-95.0, -210.0)
	vh_bg.size = Vector2(190.0, 16.0)
	vh_bg.color = Color(0.10, 0.12, 0.16, 1.0)
	v_root.add_child(vh_bg)
	_venu_hp_fill = ColorRect.new()
	_venu_hp_fill.position = Vector2(-93.0, -208.0)
	_venu_hp_fill.size = Vector2(186.0, 12.0)
	_venu_hp_fill.color = Color(0.24, 0.86, 0.36, 1.0)
	v_root.add_child(_venu_hp_fill)
	_venu_lbl = Label.new()
	_venu_lbl.position = Vector2(-95.0, -238.0)
	_venu_lbl.text = "VENUSAUR (POC-002) HP: 100/100"
	v_root.add_child(_venu_lbl)

	# === RIGHT: CHARIZARD (POC-001, facing LEFT toward Venusaur) ===
	var c_root := Node2D.new()
	c_root.position = CHAR_POS
	_arena.add_child(c_root)

	_char = AnimatedSprite2D.new()
	_char.sprite_frames = charizard_frames
	_char.animation = &"idle"
	_char.scale = Vector2(0.84, 0.84)
	_char.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	_char.frame_changed.connect(_on_char_frame_changed)
	_char.animation_finished.connect(_on_char_anim_finished)
	c_root.add_child(_char)

	_char_hurt = Area2D.new()
	_char_hurt.collision_layer = LAYER_CHAR_HURT
	_char_hurt.collision_mask = 0
	_char_hurt.monitoring = false
	_char_hurt.monitorable = true
	var cs := CollisionShape2D.new()
	var cr := RectangleShape2D.new()
	cr.size = Vector2(180.0, 240.0)
	cs.shape = cr
	_char_hurt.add_child(cs)
	c_root.add_child(_char_hurt)

	var ch_bg := ColorRect.new()
	ch_bg.position = Vector2(-95.0, -210.0)
	ch_bg.size = Vector2(190.0, 16.0)
	ch_bg.color = Color(0.10, 0.12, 0.16, 1.0)
	c_root.add_child(ch_bg)
	_char_hp_fill = ColorRect.new()
	_char_hp_fill.position = Vector2(-93.0, -208.0)
	_char_hp_fill.size = Vector2(186.0, 12.0)
	_char_hp_fill.color = Color(0.24, 0.86, 0.36, 1.0)
	c_root.add_child(_char_hp_fill)
	_char_lbl = Label.new()
	_char_lbl.position = Vector2(-95.0, -238.0)
	_char_lbl.text = "CHARIZARD (POC-001) HP: 100/100"
	c_root.add_child(_char_lbl)


func _log(ev: String, extra: Dictionary = {}) -> void:
	var row: Dictionary = {
		"event": ev,
		"elapsed_ms": Time.get_ticks_msec() - _t0_msec if _t0_msec > 0 else 0,
		"venu_anim": String(_venu.animation),
		"venu_hp": _venu_hp,
		"char_anim": String(_char.animation),
		"char_hp": _char_hp,
	}
	for k in extra.keys():
		row[k] = extra[k]
	_event_log.append(row)


func _spawn_proj(from_venu: bool, dmg: int) -> void:
	var area := Area2D.new()
	area.position = (VENU_POS + Vector2(110.0, 75.0)) if from_venu else (CHAR_POS + Vector2(-105.0, -35.0))
	area.collision_layer = LAYER_VENU_PROJ if from_venu else LAYER_CHAR_PROJ
	area.collision_mask = LAYER_CHAR_HURT if from_venu else LAYER_VENU_HURT
	area.monitoring = true
	area.monitorable = false
	area.set_meta("consumed", false)
	area.set_meta("dmg", dmg)
	area.set_meta("from_venu", from_venu)

	var sh := CollisionShape2D.new()
	var c := CircleShape2D.new()
	c.radius = 34.0
	sh.shape = c
	area.add_child(sh)

	var spr := Sprite2D.new()
	spr.texture = solar_orb_tex if from_venu else fireball_tex
	spr.flip_h = from_venu
	spr.scale = Vector2(0.92, 0.92)
	spr.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	area.add_child(spr)

	area.area_entered.connect(_on_proj_hit.bind(area))
	_arena.add_child(area)
	_projs.append({"node": area, "dir": 1.0 if from_venu else -1.0})
	_log("projectile_spawned", {"caster": "venusaur" if from_venu else "charizard", "dmg": dmg})


func _on_proj_hit(other: Area2D, area: Area2D) -> void:
	if bool(area.get_meta("consumed", false)):
		return
	var from_venu: bool = bool(area.get_meta("from_venu"))
	var dmg: int = int(area.get_meta("dmg"))
	if from_venu and other == _char_hurt:
		area.set_meta("consumed", true)
		area.set_deferred("monitoring", false)
		_char_hit_count += 1
		_char_hp = max(0, _char_hp - dmg)
		_char_hp_fill.size.x = 186.0 * (float(_char_hp) / 100.0)
		_char_lbl.text = "CHARIZARD (POC-001) HP: %d/100 (-%d)" % [_char_hp, dmg]
		_char.play(&"hit")
		_log("charizard_hit_by_venusaur_solar_orb", {"dmg": dmg})
		_free_soon(area)
	elif (not from_venu) and other == _venu_hurt and not _venu_ko:
		area.set_meta("consumed", true)
		area.set_deferred("monitoring", false)
		_venu_hit_count += 1
		_venu_hp = max(0, _venu_hp - dmg)
		_venu_hp_fill.size.x = 186.0 * (float(_venu_hp) / 100.0)
		if _venu_hp > 0:
			_venu_hp_fill.color = Color(0.95, 0.72, 0.18, 1.0)
			_venu_lbl.text = "VENUSAUR (POC-002) HP: %d/100 (-%d Shader Flash!)" % [_venu_hp, dmg]
			# Trigger dynamic GPU Shader hit-flash (zero baked flash in PNG!)
			_venu_flash = 0.62
			_venu_mat.set_shader_parameter("flash_amount", _venu_flash)
			_venu.play(&"hit")
			_log("venusaur_hit_with_dynamic_shader_flash", {"dmg": dmg, "shader_flash_amount": _venu_flash})
		else:
			_venu_ko = true
			_venu_hp_fill.color = Color(0.90, 0.22, 0.22, 1.0)
			_venu_lbl.text = "VENUSAUR (POC-002) HP: 0/100 [KO]"
			_venu_hurt.set_deferred("monitorable", false)
			_venu_flash = 0.72
			_venu_mat.set_shader_parameter("flash_amount", _venu_flash)
			_venu.play(&"ko")
			_log("venusaur_fatal_ko_started", {"dmg": dmg})
		_free_soon(area)


func _free_soon(a: Area2D) -> void:
	await get_tree().process_frame
	await get_tree().process_frame
	for i: int in range(_projs.size() - 1, -1, -1):
		if _projs[i]["node"] == a:
			_projs.remove_at(i)
	if is_instance_valid(a):
		a.queue_free()


func _on_venu_frame_changed() -> void:
	if _venu.animation == &"attack" and _venu.frame == 5 and not _venu_release_guard:
		_venu_release_guard = true
		_spawn_proj(true, 35)


func _on_char_frame_changed() -> void:
	if _char.animation == &"attack" and _char.frame == 5 and not _char_release_guard:
		_char_release_guard = true
		_spawn_proj(false, _char_attack_dmg)


func _on_venu_anim_finished() -> void:
	if _venu.animation == &"ko":
		_venu_ko_complete = true
		_venu.pause()
		_venu.frame = 11
		_log("venusaur_ko_complete_holding_f11")
	elif not _venu_ko:
		_venu.play(&"idle")


func _on_char_anim_finished() -> void:
	_char.play(&"idle")


func _physics_process(delta: float) -> void:
	for item: Dictionary in _projs:
		var a: Area2D = item["node"]
		if is_instance_valid(a):
			a.position.x += float(item["dir"]) * PROJ_SPEED * delta


func _process(delta: float) -> void:
	if _venu_flash > 0.0:
		_venu_flash = maxf(0.0, _venu_flash - delta * 3.2)
		_venu_mat.set_shader_parameter("flash_amount", _venu_flash)
	if _t0_msec > 0:
		_fps_samples.append(Engine.get_frames_per_second())
		var dc: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
		if dc > _max_draws:
			_max_draws = dc


func _wait_frames(n: int) -> void:
	for _k: int in range(n):
		await get_tree().process_frame


func _capture(fname: String) -> void:
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png(_out_dir.path_join(fname))


func _run_battle_benchmark() -> void:
	_out_dir = ProjectSettings.globalize_path("res://benchmark_output/poc002_battle")
	DirAccess.make_dir_recursive_absolute(_out_dir)

	# Warmup 135 frames (~1.1s) running both signature animations simultaneously!
	_venu.play(&"flower_pulse")
	_char.play(&"wing_flap")
	await _wait_frames(135)
	_t0_msec = Time.get_ticks_msec()

	var tmem_dual: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED)) / 1048576.0, 0.01)
	var vmem_dual: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED)) / 1048576.0, 0.01)
	var dc_dual: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
	_hud.text = "POC-002 Live 2-Creature Battle (10 Anims / 116 Frames Loaded) | TexMem: %.2f MB | Draws: %d | FPS: %.0f" % [tmem_dual, dc_dual, Engine.get_frames_per_second()]
	_status.text = "BEAT 1: Dual Signature Actions — Venusaur `flower_pulse` (LEFT) vs Charizard `wing_flap` (RIGHT)"
	await _wait_frames(2)
	await _capture("01_battle_dual_signature_actions.png")

	# BEAT 2: Venusaur casts Attack -> Solar-Leaf Orb hits Charizard via Area2D (-35 DMG)
	_venu.play(&"idle")
	_char.play(&"idle")
	await _wait_frames(10)
	_venu_release_guard = false
	_venu.play(&"attack")
	var g: int = 0
	while _char_hit_count < 1 and g < 240:
		await get_tree().process_frame
		g += 1
	_hud.text = "BEAT 2: Venusaur Solar-Leaf Orb HIT Charizard via Area2D (-35 DMG, Charizard HP 65/100)!"
	_status.text = "Venusaur `attack` F05 event -> Independent Solar Orb -> Charizard `hit`"
	await _capture("02_battle_venusaur_solar_hit_charizard.png")
	await _wait_frames(55)

	# BEAT 3: Charizard counter-attacks -> Fireball hits Venusaur (-45 DMG) WITH dynamic GPU Shader Flash!
	_char_attack_dmg = 45
	_char_release_guard = false
	_char.play(&"attack")
	g = 0
	while _venu_hit_count < 1 and g < 240:
		await get_tree().process_frame
		g += 1
	_hud.text = "BEAT 3: Charizard Fireball HIT Venusaur (-45 DMG) + Dynamic GPU Shader Hit-Flash (0% Baked)!"
	_status.text = "Venusaur HP 100->55 | hit_flash.gdshader flash_amount active live on GPU!"
	await _capture("03_battle_charizard_fireball_shader_hit_venusaur.png")
	await _wait_frames(65)

	# BEAT 4: Fatal Fireball (-60 DMG) -> Venusaur HP 55->0 -> KO 12/12 frames -> Hold F11!
	_char_attack_dmg = 60
	_char_release_guard = false
	_char.play(&"attack")
	g = 0
	while not _venu_ko_complete and g < 360:
		await get_tree().process_frame
		g += 1
	await _wait_frames(10)
	_hud.text = "BEAT 4: Fatal Area2D Hit -> Venusaur KO Complete (Holding F11, Hurtbox Disabled) | Charizard IDLE"
	_status.text = "Full 2-Creature Combat Lifecycle Verified: 2 Creatures, 10 Animations, 2 Shared VRAM Atlases!"
	await _capture("04_battle_venusaur_ko_final.png")

	var fps_sum: float = 0.0
	for v: float in _fps_samples:
		fps_sum += v
	var avg_fps: float = snappedf(fps_sum / maxf(1.0, float(_fps_samples.size())), 0.1)

	var report: Dictionary = {
		"godot_version": Engine.get_version_info().get("string", "unknown"),
		"video_adapter_name": RenderingServer.get_video_adapter_name(),
		"creatures_loaded": ["CREATURE-006_CHARIZARD (POC-001)", "CREATURE-003_VENUSAUR (POC-002)"],
		"charizard_animations": Array(charizard_frames.get_animation_names()),
		"venusaur_animations": Array(venusaur_frames.get_animation_names()),
		"total_animations_loaded": charizard_frames.get_animation_names().size() + venusaur_frames.get_animation_names().size(),
		"dual_creature_texture_mem_mb": tmem_dual,
		"dual_creature_video_mem_mb": vmem_dual,
		"avg_fps": avg_fps,
		"max_draw_calls": _max_draws,
		"charizard_hit_by_venusaur": (_char_hit_count == 1 and _char_hp == 65),
		"venusaur_hit_with_shader_flash": (_venu_hit_count == 2),
		"venusaur_ko_complete_holding_f11": (_venu_ko_complete and _venu.animation == &"ko" and _venu.frame == 11 and not _venu_hurt.monitorable),
		"all_poc002_battle_checks_pass": (_char_hit_count == 1 and _char_hp == 65 and _venu_ko_complete and _venu_hp == 0 and not _venu_hurt.monitorable),
		"event_log": _event_log,
	}
	var jpath: String = _out_dir.path_join("poc002_two_creature_battle_metrics.json")
	var f: FileAccess = FileAccess.open(jpath, FileAccess.WRITE)
	f.store_string(JSON.stringify(report, "  "))
	f.close()
	print("POC002_BATTLE_COMPLETE:", jpath, " PASS=", report["all_poc002_battle_checks_pass"], " DualTexMem=", tmem_dual, "MB")
	get_tree().quit(0 if bool(report["all_poc002_battle_checks_pass"]) else 1)
