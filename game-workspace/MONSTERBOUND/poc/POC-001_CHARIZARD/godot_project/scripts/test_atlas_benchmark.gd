extends Node2D
## Godot 4.8 Tier D.1 Isolated Texture Memory, Batching & Visual Quality Benchmark.
## Loads STRICTLY ONE SpriteFrames resource per process invocation (no preload of other modes!)
## so RENDERING_INFO_TEXTURE_MEM_USED reflects exact real VRAM footprint of that configuration:
##   --mode=baseline          : 5 separate un-trimmed 512x512 Lossless PNG sheets
##   --mode=trimmed_lossless  : 1 shared trimmed PNG atlas (Lossless, AtlasTexture margin preserved)
##   --mode=trimmed_vram      : 1 shared trimmed PNG atlas (GPU VRAM Compressed BC7/BPTC)

const BG_GRASS := Color(0.239, 0.545, 0.251, 1.0)

@onready var _bg: ColorRect = $Background
@onready var _arena: Node2D = $Arena
@onready var _hud: Label = $CanvasLayer/HUD

var _sprites: Array[AnimatedSprite2D] = []


func _ready() -> void:
	_bg.color = BG_GRASS
	var mode: String = "baseline"
	for arg: String in OS.get_cmdline_user_args():
		if arg.begins_with("--mode="):
			mode = arg.substr(7)
	_run_mode(mode)


func _wait_frames(n: int) -> void:
	for _k: int in range(n):
		await get_tree().process_frame


func _run_mode(mode: String) -> void:
	var res_path: String = "res://resources/charizard_multi_anim_frames.tres"
	var label_title: String = "BASELINE: 5x Un-Trimmed 512x512 Lossless Sheets"
	if mode == "trimmed_lossless":
		res_path = "res://resources/charizard_atlas_trimmed_lossless.tres"
		label_title = "OPT A: 1x Trimmed Shared Atlas (Lossless PNG)"
	elif mode == "trimmed_vram":
		res_path = "res://resources/charizard_atlas_trimmed_vram.tres"
		label_title = "OPT B: 1x Trimmed Shared Atlas (GPU VRAM Compressed BC7)"

	var sf: SpriteFrames = ResourceLoader.load(res_path, "SpriteFrames")
	var showcase: Array = [
		[&"idle", 0, -480.0, "IDLE F00"],
		[&"wing_flap", 5, -240.0, "WING FLAP F05"],
		[&"attack", 5, 0.0, "ATTACK F05"],
		[&"hit", 0, 240.0, "HIT F00"],
		[&"ko", 8, 480.0, "KO F08"],
	]
	for item in showcase:
		var spr := AnimatedSprite2D.new()
		spr.sprite_frames = sf
		spr.animation = item[0]
		spr.position = Vector2(float(item[2]), 24.0)
		spr.scale = Vector2(0.56, 0.56)
		spr.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR
		spr.play(item[0])
		_arena.add_child(spr)
		_sprites.append(spr)

		var lbl := Label.new()
		lbl.position = Vector2(float(item[2]) - 64.0, 178.0)
		lbl.text = String(item[3])
		_arena.add_child(lbl)

	# Warmup 135 frames (~1.1s) so all textures upload to GPU and FPS stabilizes
	await _wait_frames(135)

	var fps_sum: float = 0.0
	var draws_max: int = 0
	for _i: int in range(60):
		await get_tree().process_frame
		fps_sum += Engine.get_frames_per_second()
		var dc: int = RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
		if dc > draws_max:
			draws_max = dc

	var avg_fps: float = snappedf(fps_sum / 60.0, 0.1)
	var tmem_mb: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED)) / 1048576.0, 0.01)
	var vmem_mb: float = snappedf(float(RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_VIDEO_MEM_USED)) / 1048576.0, 0.01)

	# Lock exact deterministic keyframes across all 3 modes so pixel PSNR comparison is apples-to-apples!
	for idx: int in range(_sprites.size()):
		_sprites[idx].pause()
		_sprites[idx].frame = int(showcase[idx][1])

	_hud.text = "%s | TexMem: %.2f MB | VideoMem: %.2f MB | Draws: %d | FPS: %.0f" % [
		label_title,
		tmem_mb,
		vmem_mb,
		draws_max,
		avg_fps,
	]
	await _wait_frames(3)
	await RenderingServer.frame_post_draw

	var out_dir: String = ProjectSettings.globalize_path("res://benchmark_output/d1_validation")
	DirAccess.make_dir_recursive_absolute(out_dir)
	var img_name: String = "bench_%s.png" % mode
	get_viewport().get_texture().get_image().save_png(out_dir.path_join(img_name))

	var metrics: Dictionary = {
		"mode": mode,
		"resource": res_path,
		"animations_loaded": Array(sf.get_animation_names()),
		"avg_fps": avg_fps,
		"max_draw_calls": draws_max,
		"texture_mem_mb": tmem_mb,
		"video_mem_mb": vmem_mb,
		"screenshot": img_name,
	}
	var jpath: String = out_dir.path_join("bench_%s.json" % mode)
	var f: FileAccess = FileAccess.open(jpath, FileAccess.WRITE)
	f.store_string(JSON.stringify(metrics, "  "))
	f.close()
	print("ATLAS_BENCH_DONE:", mode, " TexMem=", tmem_mb, "MB Draws=", draws_max, " FPS=", avg_fps)
	get_tree().quit(0)
