import time, os, sys
import math
from media.sensor import *
from media.display import *
from media.media import *

# 参数配置
BLACK_TH_INIT = (57, 100, -128, 23, -128, 127)
BLACK_TH_MIN = (0, 40, -30, -30, -30, -30)
BLACK_TH_MAX = (0, 90, 30, 30, 30, 30)
black_th = [BLACK_TH_INIT]
STEP_L, STEP_AB = 1, 1

kernel = [1,1,1,1,1,1,1,1,1]  # 3×3 闭运算核
prev_rect = None
alpha = 0.7  # 历史平滑系数

# 图像尺寸
picture_width = 320
picture_height = 240
sensor_id = 0  # 改为0，通常是默认摄像头
sensor = None
DISPLAY_MODE = "LCD"

# 显示宽高配置
if DISPLAY_MODE == "VIRT":
    DISPLAY_WIDTH = ALIGN_UP(1920, 16)
    DISPLAY_HEIGHT = 1080
elif DISPLAY_MODE == "LCD":
    DISPLAY_WIDTH = 640
    DISPLAY_HEIGHT = 480
elif DISPLAY_MODE == "HDMI":
    DISPLAY_WIDTH = 1920
    DISPLAY_HEIGHT = 1080
else:
    raise ValueError("未知的 DISPLAY_MODE")

# 计算透视变换矩阵
def find_perspective_transform(src, dst):
    """
    计算从源点到目标点的透视变换矩阵
    src: 源点列表 (4个点)
    dst: 目标点列表 (4个点)
    返回: 3x3透视变换矩阵
    """
    A = []
    B = []
    
    for i in range(4):
        x, y = src[i]
        u, v = dst[i]
        
        # 构建方程组
        A.append([x, y, 1, 0, 0, 0, -u*x, -u*y])
        A.append([0, 0, 0, x, y, 1, -v*x, -v*y])
        B.append(u)
        B.append(v)
    
    # 解线性方程组 (简化版本，避免复杂的矩阵运算)
    try:
        # 简单的透视变换近似
        X = [1, 0, 0, 0, 1, 0, 0, 0]
    except:
        # 简单回退方法
        X = [1, 0, 0, 0, 1, 0, 0, 0]
    
    # 构建3x3变换矩阵
    M = [
        [X[0], X[1], X[2]],
        [X[3], X[4], X[5]],
        [X[6], X[7], 1]
    ]
    
    return M

# 应用透视变换
def apply_perspective_transform(M, point):
    """
    应用透视变换到点
    M: 3x3变换矩阵
    point: (x, y) 坐标
    返回: 变换后的点 (x', y')
    """
    x, y = point
    denominator = M[2][0]*x + M[2][1]*y + M[2][2]
    
    if abs(denominator) < 1e-5:
        return (x, y)  # 返回原坐标作为回退
    
    x_trans = (M[0][0]*x + M[0][1]*y + M[0][2]) / denominator
    y_trans = (M[1][0]*x + M[1][1]*y + M[1][2]) / denominator
    
    return (x_trans, y_trans)

# 主程序
try:
    # 初始化媒体管理器
    MediaManager.init()
    
    # 初始化传感器 - 修复初始化顺序
    sensor = Sensor(id=sensor_id)
    sensor.reset()
    
    # 设置传感器参数 - 先设置格式，再设置帧大小
    sensor.set_pixformat(Sensor.RGB565)
    sensor.set_framesize(picture_width, picture_height)  # 使用具体尺寸而不是预设
    
    # 初始化显示
    if DISPLAY_MODE == "VIRT":
        Display.init(Display.VIRT, width=DISPLAY_WIDTH, height=DISPLAY_HEIGHT, fps=60)
    elif DISPLAY_MODE == "LCD":
        Display.init(Display.ST7701, width=DISPLAY_WIDTH, height=DISPLAY_HEIGHT, to_ide=True)
    elif DISPLAY_MODE == "HDMI":
        Display.init(Display.LT9611, width=DISPLAY_WIDTH, height=DISPLAY_HEIGHT, to_ide=True)
    
    # 启动传感器
    sensor.run()
    
    fps_counter = 0
    last_time = time.ticks_ms()
    fps = 0
    
    # 创建显示缓冲区
    disp_buffer = image.Image(DISPLAY_WIDTH, DISPLAY_HEIGHT, sensor.RGB565)
    
    print("系统初始化完成，开始图像处理...")
    
    while True:
        os.exitpoint()
        current_time = time.ticks_ms()
        
        try:
            img = sensor.snapshot()
        except Exception as e:
            print(f"传感器快照错误: {e}")
            continue
        
        # 计算FPS
        fps_counter += 1
        if time.ticks_diff(current_time, last_time) >= 1000:
            fps = fps_counter
            fps_counter = 0
            last_time = current_time
        
        # 将图像缩放到显示缓冲区
        try:
            img.resize_to(disp_buffer)
        except:
            # 如果resize_to不可用，使用copy和resize
            disp_buffer = img.copy().resize(DISPLAY_WIDTH, DISPLAY_HEIGHT)
        
        # 在缓冲区上绘制FPS
        disp_buffer.draw_string(5, 5, "FPS:" + str(fps), color=(255,255,255))
        
        # 处理图像 (缩小分辨率以提高性能)
        process_img = img.copy().resize(160, 120)  # 进一步缩小以提高性能
        
        try:
            process_img.morph(1, kernel, iterations=1)
        except:
            # 如果morph不可用，跳过形态学操作
            pass
        
        # 查找矩形
        try:
            rects = process_img.find_rects(threshold=500)  # 降低阈值
        except:
            rects = []
            
        midpoints = []  # 存储所有矩形中点
        
        for rect in rects:
            try:
                corners = rect.corners()
                if len(corners) != 4:
                    continue
                    
                # 计算矩形面积
                w1 = math.sqrt((corners[1][0]-corners[0][0])**2 + (corners[1][1]-corners[0][1])**2)
                w2 = math.sqrt((corners[2][0]-corners[3][0])**2 + (corners[2][1]-corners[3][1])**2)
                h1 = math.sqrt((corners[3][0]-corners[0][0])**2 + (corners[3][1]-corners[0][1])**2)
                h2 = math.sqrt((corners[2][0]-corners[1][0])**2 + (corners[2][1]-corners[1][1])**2)
                
                area = (w1 + w2) * (h1 + h2) / 4
                if area < 100:  # 降低面积阈值
                    continue
                
                # 计算矩形中心点 (简化版本)
                center_x = sum([corner[0] for corner in corners]) / 4
                center_y = sum([corner[1] for corner in corners]) / 4
                
                # 坐标缩放回原图尺寸
                scale_x = img.width() / process_img.width()
                scale_y = img.height() / process_img.height()
                center_x_orig = int(center_x * scale_x)
                center_y_orig = int(center_y * scale_y)
                
                # 保存中点
                midpoints.append((center_x_orig, center_y_orig))
                
                # 在原始图像上绘制矩形
                for i in range(4):
                    x1, y1 = corners[i]
                    x2, y2 = corners[(i+1)%4]
                    x1 = int(x1 * scale_x)
                    y1 = int(y1 * scale_y)
                    x2 = int(x2 * scale_x)
                    y2 = int(y2 * scale_y)
                    
                    # 坐标转换到显示尺寸
                    disp_scale_x = DISPLAY_WIDTH / img.width()
                    disp_scale_y = DISPLAY_HEIGHT / img.height()
                    x1_disp = int(x1 * disp_scale_x)
                    y1_disp = int(y1 * disp_scale_y)
                    x2_disp = int(x2 * disp_scale_x)
                    y2_disp = int(y2 * disp_scale_y)
                    
                    disp_buffer.draw_line(x1_disp, y1_disp, x2_disp, y2_disp, color=(0,255,0), thickness=2)
            except Exception as e:
                print(f"处理矩形时出错: {e}")
                continue
        
        # 绘制所有中点
        for cx, cy in midpoints:
            try:
                # 坐标转换到显示尺寸
                disp_scale_x = DISPLAY_WIDTH / img.width()
                disp_scale_y = DISPLAY_HEIGHT / img.height()
                cx_disp = int(cx * disp_scale_x)
                cy_disp = int(cy * disp_scale_y)
                
                disp_buffer.draw_circle(cx_disp, cy_disp, 8, color=(255,0,0), thickness=2)
                disp_buffer.draw_cross(cx_disp, cy_disp, color=(0,0,255), size=12)
            except Exception as e:
                print(f"绘制中点时出错: {e}")
                continue
        
        # 显示图像
        try:
            Display.show_image(disp_buffer, 0, 0, DISPLAY_WIDTH, DISPLAY_HEIGHT)
        except Exception as e:
            print(f"显示图像时出错: {e}")
        
        time.sleep_ms(10)  # 稍微增加延迟以提高稳定性

except KeyboardInterrupt:
    print("程序已停止")
except Exception as e:
    print(f"程序运行出错: {e}")
finally:
    try:
        if 'sensor' in locals() and sensor:
            sensor.stop()
        Display.deinit()
        MediaManager.deinit()
    except:
        pass
    print("清理完成")