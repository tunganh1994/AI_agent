extends Node2D
## Godot 4.8 multi-animation verification harness (Tier A Idle + Tier B Wing Flap).

@export var sprite_frames: SpriteFrames = preload("res://resources/charizard_multi_anim_frames.tres")

const BG_GRASS := Color(0.239, 0.545, 0.251, 1.0)
const BG_DARK := Color(0.071, 0.086, 0.125, 1.0)

@onready var _bg: ColorRect = $Background
@onready var _hud: Label = $CanvasLayer/HUD
@onready var _container: Node2D = $Creatures

var _instances: Array[AnimatedSprite2D] = []


func _ready() -> void:
	_bg.color = BG_GRASS
	if OS.get_cmdline_user_args().has("--run-wingflap-bench"):
		_run_benchmark()
	else:
		_spawn_dual()


func _clear() -> void:
	for inst: AnimatedSprite2D in _instances:
		inst.queue_free()
	_instances.clear()


func _spawn_single(anim_name: StringName, bg: Color) -> AnimatedSprite2D:
	_clear()
	_bg.color = bg
	var spr := AnimatedSprite2D.new()
	spr.sprite_frames = sprite_frames
	spr.animation = anim_name
	spr.scale = Vector2(1.05, 1.05)
	spr.position = Vector2(0.0, 12.0)
	spr.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	spr.play(anim_name)
	_container.add_child(spr)
	_instances.append(spr)
	return spr


func _spawn_dual() -> void:
	_clear()
	_bg.color = BG_GRASS
	var left := AnimatedSprite2D.new()
	left.sprite_frames = sprite_frames
	left.animation = &"idle"
	left.scale = Vector2(0.88, 0.88)
	left.position = Vector2(-260.0, 18.0)
	left.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	left.play(&"idle")
	_container.add_child(left)
	_instances.append(left)

	var right := AnimatedSprite2D.new()
	right.sprite_frames = sprite_frames
	right.animation = &"wing_flap"
	right.scale = Vector2(0.88, 0.88)
	right.position = Vector2(260.0, 18.0)
	right.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
	right.play(&"wing_flap")
	_container.add_child(right)
	_instances.append(right)


func _spawn_grid(count: int, anim_name: StringName) -> void:
	_clear()
	_bg.color = BG_GRASS
	var cols: int = int(ceil(sqrt(float(count))))
	var rows: int = int(ceil(float(count) / float(cols)))
	var cell_scale: float = 0.26
	var spacing_x: float = 512.0 * cell_scale * 0.94
	var spacing_y: float = 512.0 * cell_scale * 0.88
	var start := Vector2(-spacing_x * float(cols - 1) * 0.5, -spacing_y * float(rows - 1) * 0.5 + 16.0)
	for i: int in range(count):
		var c: int = i % cols
		@warning_ignore("integer_division")
		var r: int = i / cols
		var spr := AnimatedSprite2D.new()
		spr.sprite_frames = sprite_frames
		spr.animation = anim_name
		spr.scale = Vector2(cell_scale, cell_scale)
		spr.position = start + Vector2(float(c) * spacing_x, float(r) * spacing_y)
		spr.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		spr.frame = i % 12
		spr.play(anim_name)
		_container.add_child(spr)
		_instances.append(spr)


func _wait_frames(n: int) -> void:
	for _k: int in range(n):
		await get_tree().process_frame


func _capture(out_dir: String, fname: String) -> void:
	await RenderingServer.frame_post_draw
	var img: Image = get_viewport().get_texture().get_image()
	img.save_png(out_dir.path_join(fname))


func _run_benchmark() -> void:
	var out_dir: String = ProjectSettings.globalize_path("res://benchmark_output/wing_flap")
	DirAccess.make_dir_recursive_absolute(out_dir)

	# Warmup 1.1s for stable FPS counter
	var spr: AnimatedSprite2D = _spawn_single(&"wing_flap", BG_GRASS)
	await _wait_frames(135)

	# Observe all 12 frames [0..11] looping on wing_flap
	var seen: Dictionary = {}
	var fps_sum: float = 0.0
	var draws_max: int = 0
	for _i: int in range(145):
		await get_tree().process_frame
		seen[spr.frame] = true
		fps_sum += Engine.get_frames_per_second()
		var dc: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
		if dc > draws_max:
			draws_max = dc

	var seen_list: Array = seen.keys()
	seen_list.sort()
	var single_fps: float = snappedf(fps_sum / 145.0, 0.1)

	# Capture High Peak F03 and Low Peak F06 on Grass
	spr.pause()
	spr.frame = 3
	_hud.text = "Godot 4.8 Tier B Wing Flap | F03 HIGH PEAK | FPS: %.0f | Draws: %d | BG: grass" % [single_fps, draws_max]
	await _wait_frames(3)
	await _capture(out_dir, "01_wingflap_f03_high_grass.png")

	spr.frame = 5
	_hud.text = "Godot 4.8 Wing Flap V3 | F05 AIR BILLOW DOWNSTROKE | FPS: %.0f | Draws: %d | BG: grass" % [single_fps, draws_max]
	await _wait_frames(3)
	await _capture(out_dir, "02_wingflap_f06_low_grass.png")

	# Dark BG alpha check at F06
	_bg.color = BG_DARK
	_hud.text = "Godot 4.8 Tier B Wing Flap | F06 DOWNSTROKE | BG: dark (#121620) | Filter: LINEAR"
	await _wait_frames(3)
	await _capture(out_dir, "03_wingflap_dark_linear.png")

	# Dual side-by-side: LEFT=idle (F00), RIGHT=wing_flap (F06) from SAME V8 source!
	_spawn_dual()
	await _wait_frames(15)
	_instances[0].pause()
	_instances[0].frame = 0
	_instances[1].pause()
	_instances[1].frame = 6
	var dual_draws: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
	var dual_tmem: float = float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED)) / 1048576.0
	_hud.text = "Same V8 Asset — LEFT: Idle V3 | RIGHT: Wing Flap V3 (Aero Billow) | Draws: %d | TexMem: %.1f MB" % [dual_draws, dual_tmem]
	await _wait_frames(3)
	await _capture(out_dir, "04_dual_idle_vs_wingflap.png")

	# 25-creature Wing Flap stress test
	_spawn_grid(25, &"wing_flap")
	await _wait_frames(40)
	var s_fps: float = 0.0
	var s_draws: int = 0
	for _k: int in range(60):
		await get_tree().process_frame
		s_fps += Engine.get_frames_per_second()
		var d: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
		if d > s_draws:
			s_draws = d
	var stress_fps: float = snappedf(s_fps / 60.0, 0.1)
	var tmem_mb: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED)) / 1048576.0, 0.01)
	var vmem_mb: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED)) / 1048576.0, 0.01)
	_hud.text = "Godot 4.8 Wing Flap Stress (25 creatures, 12f@12FPS) | FPS: %.0f | Draws: %d | TexMem: %.1f MB" % [stress_fps, s_draws, tmem_mb]
	await _wait_frames(3)
	await _capture(out_dir, "05_wingflap_stress_25.png")

	var report: Dictionary = {
		"godot_version": Engine.get_version_info().get("string", "unknown"),
		"video_adapter_name": RenderingServer.get_video_adapter_name(),
		"animations_loaded": Array(sprite_frames.get_animation_names()),
		"wing_flap_frame_count": sprite_frames.get_frame_count(&"wing_flap"),
		"wing_flap_fps": sprite_frames.get_animation_speed(&"wing_flap"),
		"wing_flap_loop": sprite_frames.get_animation_loop(&"wing_flap"),
		"observed_wing_flap_frames": seen_list,
		"single_wing_flap_fps_avg": single_fps,
		"single_wing_flap_draws_max": draws_max,
		"dual_idle_vs_wingflap_draws": dual_draws,
		"stress_25_wing_flap_fps_avg": stress_fps,
		"stress_25_wing_flap_draws_max": s_draws,
		"texture_mem_mb": tmem_mb,
		"video_mem_mb": vmem_mb,
	}
	var jpath: String = out_dir.path_join("godot_wing_flap_metrics.json")
	var f: FileAccess = FileAccess.open(jpath, FileAccess.WRITE)
	f.store_string(JSON.stringify(report, "  "))
	f.close()
	print("WING_FLAP_BENCH_COMPLETE:", jpath)
	get_tree().quit(0)
