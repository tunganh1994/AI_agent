extends Node2D
## Godot 4 verification & stress-test harness for POC-001 Charizard Idle V3.
## Controls:
##   1 / 2 / 3 / 4 : Spawn 1 / 9 / 25 / 50 AnimatedSprite2D instances
##   B             : Cycle background (Grass #3D8B40 -> Dark #121620 -> Light #F5F7FA)
##   F             : Toggle Linear vs Nearest texture filtering (check halo/bleeding)
##   + / -         : Zoom in/out to inspect alpha edges & pocket cutouts

@export var sprite_frames: SpriteFrames = preload("res://charizard_idle_v3_frames.tres")

const BG_COLORS := [
	Color(0.239, 0.545, 0.251, 1.0), # Grass #3D8B40
	Color(0.071, 0.086, 0.125, 1.0), # Dark #121620
	Color(0.961, 0.969, 0.980, 1.0), # Light #F5F7FA
]

var _bg_idx := 0
var _use_linear := true
var _count := 1
var _instances: Array[AnimatedSprite2D] = []

@onready var _bg: ColorRect = $Background
@onready var _hud: Label = $CanvasLayer/HUD
@onready var _container: Node2D = $Creatures


func _ready() -> void:
	_bg.color = BG_COLORS[_bg_idx]
	_spawn_grid(1)


func _unhandled_input(event: InputEvent) -> void:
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
			_bg_idx = (_bg_idx + 1) % BG_COLORS.size()
			_bg.color = BG_COLORS[_bg_idx]
		KEY_F:
			_use_linear = not _use_linear
			_apply_filter()


func _spawn_grid(target_count: int) -> void:
	for inst in _instances:
		inst.queue_free()
	_instances.clear()
	_count = target_count

	var cols := int(ceil(sqrt(float(target_count))))
	var rows := int(ceil(float(target_count) / float(cols)))
	var cell_scale := clampf(1.0 / maxf(float(cols) * 0.55, 1.0), 0.22, 0.85)
	var spacing_x := 220.0 * cell_scale * 1.65
	var spacing_y := 220.0 * cell_scale * 1.50
	var start := Vector2(-spacing_x * (cols - 1) * 0.5, -spacing_y * (rows - 1) * 0.5)

	for i in range(target_count):
		var c := i % cols
		var r := i / cols
		var spr := AnimatedSprite2D.new()
		spr.sprite_frames = sprite_frames
		spr.animation = &"idle"
		spr.scale = Vector2(cell_scale, cell_scale)
		spr.position = start + Vector2(c * spacing_x, r * spacing_y)
		spr.texture_filter = CanvasItem.TEXTURE_FILTER_LINEAR if _use_linear else CanvasItem.TEXTURE_FILTER_NEAREST
		# Desync start frames slightly when spawning multiple creatures
		spr.frame = i % 12
		spr.play(&"idle")
		_container.add_child(spr)
		_instances.append(spr)


func _apply_filter() -> void:
	var mode := CanvasItem.TEXTURE_FILTER_LINEAR if _use_linear else CanvasItem.TEXTURE_FILTER_NEAREST
	for inst in _instances:
		inst.texture_filter = mode


func _process(_delta: float) -> void:
	var fps := Engine.get_frames_per_second()
	var draws := RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME)
	var filt := "LINEAR" if _use_linear else "NEAREST"
	_hud.text = "POC-001 Charizard Idle V3 (12f @ 12 FPS, loop) | Instances: %d | FPS: %d | Draws: %d | Filter: %s | Keys: [1-4] count [B] bg [F] filter" % [_count, fps, draws, filt]
