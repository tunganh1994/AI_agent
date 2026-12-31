extends Node2D
## Godot 4 runtime verification & automated stress-test harness for POC-001 Charizard Idle V3.
##
## Interactive controls:
##   1 / 2 / 3 / 4 : Spawn 1 / 9 / 25 / 50 AnimatedSprite2D instances
##   B             : Cycle background (Grass #3D8B40 -> Dark #121620 -> Light #F5F7FA)
##   F             : Toggle Linear vs Nearest texture filtering
##
## Automated benchmark mode:
##   Pass `-- --run-benchmark` on the command line to execute all required visual &
##   stress-test scenarios (1, 9, 25, 50 creatures), capture viewport PNGs, record
##   real RenderingServer metrics to res://benchmark_output/godot_runtime_metrics.json,
##   and exit cleanly.

@export var sprite_frames: SpriteFrames = preload("res://resources/charizard_idle_v3_frames.tres")

const BG_COLORS := [
	Color(0.239, 0.545, 0.251, 1.0), # 0: Grass #3D8B40
	Color(0.071, 0.086, 0.125, 1.0), # 1: Dark #121620
	Color(0.961, 0.969, 0.980, 1.0), # 2: Light #F5F7FA
]
const BG_NAMES := ["grass", "dark", "light"]

var _bg_idx: int = 0
var _use_linear: bool = true
var _count: int = 1
var _instances: Array[AnimatedSprite2D] = []
var _benchmark_mode: bool = false

@onready var _bg: ColorRect = $Background
@onready var _hud: Label = $CanvasLayer/HUD
@onready var _container: Node2D = $Creatures


func _ready() -> void:
	_bg.color = BG_COLORS[_bg_idx]
	_update_hud_color()
	var user_args: PackedStringArray = OS.get_cmdline_user_args()
	_benchmark_mode = user_args.has("--run-benchmark")
	if _benchmark_mode:
		_run_automated_benchmark()
	else:
		_spawn_grid(1)


func _unhandled_input(event: InputEvent) -> void:
	if _benchmark_mode:
		return
	if not (event is InputEventKey and event.pressed and not event.echo):
		return
	match event.keycode:
		KEY_1:
			_spawn_grid(1)
		KEY_2:
			_spawn_grid(9)
		KEY_3:
			_spawn_grid(25)
		KEY_4:
			_spawn_grid(50)
		KEY_B:
			_set_bg((_bg_idx + 1) % BG_COLORS.size())
		KEY_F:
			_set_filter(not _use_linear)


func _set_bg(idx: int) -> void:
	_bg_idx = idx
	_bg.color = BG_COLORS[_bg_idx]
	_update_hud_color()


func _update_hud_color() -> void:
	# Ensure HUD text stays legible on light vs dark/grass backgrounds
	if _bg_idx == 2:
		_hud.add_theme_color_override("font_color", Color(0.08, 0.10, 0.16, 1.0))
	else:
		_hud.add_theme_color_override("font_color", Color(0.95, 0.97, 1.0, 1.0))


func _set_filter(use_linear: bool) -> void:
	_use_linear = use_linear
	var mode: CanvasItem.TextureFilter = CanvasItem.TEXTURE_FILTER_LINEAR if _use_linear else CanvasItem.TEXTURE_FILTER_NEAREST
	for inst: AnimatedSprite2D in _instances:
		inst.texture_filter = mode


func _spawn_grid(target_count: int) -> void:
	for inst: AnimatedSprite2D in _instances:
		inst.queue_free()
	_instances.clear()
	_count = target_count

	var cols: int = int(ceil(sqrt(float(target_count))))
	var rows: int = int(ceil(float(target_count) / float(cols)))
	var cell_scale: float
	if target_count == 1:
		cell_scale = 1.05
	elif target_count <= 9:
		cell_scale = 0.42
	elif target_count <= 25:
		cell_scale = 0.26
	else:
		cell_scale = 0.18

	var spacing_x: float = 512.0 * cell_scale * 0.94
	var spacing_y: float = 512.0 * cell_scale * 0.88
	var start := Vector2(-spacing_x * float(cols - 1) * 0.5, -spacing_y * float(rows - 1) * 0.5 + 16.0)
	var filter_mode: CanvasItem.TextureFilter = CanvasItem.TEXTURE_FILTER_LINEAR if _use_linear else CanvasItem.TEXTURE_FILTER_NEAREST

	for i: int in range(target_count):
		var c: int = i % cols
		@warning_ignore("integer_division")
		var r: int = i / cols
		var spr := AnimatedSprite2D.new()
		spr.sprite_frames = sprite_frames
		spr.animation = &"idle"
		spr.scale = Vector2(cell_scale, cell_scale)
		spr.position = start + Vector2(float(c) * spacing_x, float(r) * spacing_y)
		spr.texture_filter = filter_mode
		spr.frame = i % 12
		spr.play(&"idle")
		_container.add_child(spr)
		_instances.append(spr)


func _process(_delta: float) -> void:
	var fps: float = Engine.get_frames_per_second()
	var draws: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
	var tex_mb: float = float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED)) / 1048576.0
	var filt: String = "LINEAR" if _use_linear else "NEAREST"
	_hud.text = "POC-001 Charizard Idle V3 (12f@12FPS, loop) | Count: %d | FPS: %.0f | Draws: %d | TexMem: %.1f MB | BG: %s | Filter: %s" % [
		_count, fps, draws, tex_mb, BG_NAMES[_bg_idx], filt
	]


func _wait_frames(n: int) -> void:
	for _k: int in range(n):
		await get_tree().process_frame


func _capture_png(out_dir: String, filename: String) -> String:
	await RenderingServer.frame_post_draw
	var img: Image = get_viewport().get_texture().get_image()
	var abs_path: String = out_dir.path_join(filename)
	var err: int = img.save_png(abs_path)
	if err != OK:
		push_error("Failed to save screenshot: %s (err=%d)" % [abs_path, err])
	return abs_path


func _measure_scenario(label: String, count: int, bg_idx: int, use_linear: bool, warmup_frames: int, sample_frames: int, out_dir: String, screenshot_name: String) -> Dictionary:
	_set_bg(bg_idx)
	_use_linear = use_linear
	_spawn_grid(count)
	await _wait_frames(warmup_frames)

	var fps_samples: Array[float] = []
	var dt_ms_samples: Array[float] = []
	var draw_samples: Array[int] = []
	var obj_samples: Array[int] = []
	var prim_samples: Array[int] = []
	var vmem_mb: float = 0.0
	var tmem_mb: float = 0.0
	var observed_frames: Dictionary = {}

	var prev_usec: int = Time.get_ticks_usec()
	for _s: int in range(sample_frames):
		await get_tree().process_frame
		var now_usec: int = Time.get_ticks_usec()
		dt_ms_samples.append(float(now_usec - prev_usec) / 1000.0)
		prev_usec = now_usec
		fps_samples.append(Engine.get_frames_per_second())
		draw_samples.append(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME))
		obj_samples.append(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_OBJECTS_IN_FRAME))
		prim_samples.append(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME))
		vmem_mb = float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED)) / 1048576.0
		tmem_mb = float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED)) / 1048576.0
		if _instances.size() > 0:
			observed_frames[_instances[0].frame] = true

	var shot_path: String = ""
	if screenshot_name != "":
		shot_path = await _capture_png(out_dir, screenshot_name)

	var fps_sum: float = 0.0
	var fps_min: float = 999999.0
	for v: float in fps_samples:
		fps_sum += v
		if v < fps_min:
			fps_min = v
	var dt_sum: float = 0.0
	for d: float in dt_ms_samples:
		dt_sum += d
	var draw_max: int = 0
	for dc: int in draw_samples:
		if dc > draw_max:
			draw_max = dc
	var obj_max: int = 0
	for oc: int in obj_samples:
		if oc > obj_max:
			obj_max = oc
	var prim_max: int = 0
	for pc: int in prim_samples:
		if pc > prim_max:
			prim_max = pc

	var obs_list: Array = observed_frames.keys()
	obs_list.sort()

	return {
		"scenario": label,
		"creature_count": count,
		"bg": BG_NAMES[bg_idx],
		"filter": "LINEAR" if use_linear else "NEAREST",
		"fps_avg": snappedf(fps_sum / maxf(float(fps_samples.size()), 1.0), 0.1),
		"fps_min": snappedf(fps_min, 0.1),
		"frame_time_ms_avg": snappedf(dt_sum / maxf(float(dt_ms_samples.size()), 1.0), 0.01),
		"draw_calls_max": draw_max,
		"objects_max": obj_max,
		"primitives_max": prim_max,
		"video_mem_mb": snappedf(vmem_mb, 0.01),
		"texture_mem_mb": snappedf(tmem_mb, 0.01),
		"observed_sprite_frames": obs_list,
		"screenshot": screenshot_name,
		"screenshot_saved": shot_path != "",
	}


func _run_automated_benchmark() -> void:
	var out_dir: String = ProjectSettings.globalize_path("res://benchmark_output")
	DirAccess.make_dir_recursive_absolute(out_dir)

	var anim_names: PackedStringArray = sprite_frames.get_animation_names()
	var frame_count: int = sprite_frames.get_frame_count(&"idle")
	var anim_speed: float = sprite_frames.get_animation_speed(&"idle")
	var anim_loop: bool = sprite_frames.get_animation_loop(&"idle")
	var first_tex: Texture2D = sprite_frames.get_frame_texture(&"idle", 0)
	var first_size: Vector2 = first_tex.get_size() if first_tex != null else Vector2.ZERO

	var results: Array[Dictionary] = []

	# Wait 1.1s (~132 frames at 120Hz) so Engine.get_frames_per_second() refreshes after initial Vulkan startup
	_set_bg(0)
	_spawn_grid(1)
	await _wait_frames(135)

	# 1. Single creature — Grass LINEAR (sample 145 frames > 1.2s at 120Hz to observe ALL 12 frames 0..11!)
	results.append(await _measure_scenario("single_grass_linear", 1, 0, true, 15, 145, out_dir, "01_single_grass_linear.png"))

	# Capture exact closed blink frame F08 on Grass LINEAR
	if _instances.size() > 0:
		_instances[0].pause()
		_instances[0].frame = 8
		await _wait_frames(3)
		await _capture_png(out_dir, "02_single_grass_blink_f08.png")
		_instances[0].play(&"idle")

	# 2. Single creature — Dark LINEAR and Dark NEAREST (alpha halo & filtering check)
	results.append(await _measure_scenario("single_dark_linear", 1, 1, true, 20, 40, out_dir, "03_single_dark_linear.png"))
	results.append(await _measure_scenario("single_dark_nearest", 1, 1, false, 20, 40, out_dir, "04_single_dark_nearest.png"))

	# 3. Single creature — Light LINEAR
	results.append(await _measure_scenario("single_light_linear", 1, 2, true, 20, 40, out_dir, "05_single_light_linear.png"))

	# 4. Stress tests: 9, 25, 50 creatures on Grass LINEAR
	results.append(await _measure_scenario("stress_9_creatures", 9, 0, true, 40, 60, out_dir, "06_stress_9_creatures.png"))
	results.append(await _measure_scenario("stress_25_creatures", 25, 0, true, 40, 60, out_dir, "07_stress_25_creatures.png"))
	results.append(await _measure_scenario("stress_50_creatures", 50, 0, true, 40, 60, out_dir, "08_stress_50_creatures.png"))

	var report: Dictionary = {
		"godot_version": Engine.get_version_info().get("string", "unknown"),
		"video_adapter_name": RenderingServer.get_video_adapter_name(),
		"video_adapter_vendor": RenderingServer.get_video_adapter_vendor(),
		"video_adapter_type": RenderingServer.get_video_adapter_type(),
		"rendering_method": ProjectSettings.get_setting("rendering/renderer/rendering_method", "unknown"),
		"sprite_frames_verified": {
			"animations": Array(anim_names),
			"idle_frame_count": frame_count,
			"idle_fps": anim_speed,
			"idle_loop": anim_loop,
			"frame0_size": [int(first_size.x), int(first_size.y)],
		},
		"scenarios": results,
	}

	var json_path: String = out_dir.path_join("godot_runtime_metrics.json")
	var f: FileAccess = FileAccess.open(json_path, FileAccess.WRITE)
	if f != null:
		f.store_string(JSON.stringify(report, "  "))
		f.close()
	print("BENCHMARK_COMPLETE:", json_path)
	get_tree().quit(0)
