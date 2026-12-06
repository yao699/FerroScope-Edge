
"""
====================================================
K230 + OV5647 CSI-2 摄像头实时预览程序
====================================================

开发板：CanMV-K230-LP4 V3.0
摄像头：OV5647 CSI-2
开发环境：CanMV IDE
图像格式：RGB565
图像分辨率：640 x 480

功能：
1. 初始化摄像头
2. 初始化 IDE 虚拟显示
3. 初始化 MediaManager
4. 启动摄像头
5. 实时采集图像
6. 将图像传输到 CANMV IDE
7. 统计实际预览循环 FPS
8. 输出详细故障检查点
9. 异常退出时释放资源
====================================================
"""

import time

from media.sensor import *
from media.display import *
from media.media import *


# ====================================================
# 一、基础参数
# ====================================================

WIDTH = 640
HEIGHT = 480

DISPLAY_FPS = 15
DISPLAY_QUALITY = 60

PRINT_INTERVAL = 30

# 前三帧打印详细采集和显示信息
DEBUG_FRAMES = 3


# ====================================================
# 二、运行状态
# ====================================================

sensor = None

camera_started = False
display_started = False
media_started = False

frame_count = 0

last_print_time = 0


# ====================================================
# 三、资源释放函数
# ====================================================

def cleanup():

    global camera_started
    global display_started
    global media_started

    print("================================")
    print("START CLEANUP")
    print("================================")

    # 停止摄像头
    if camera_started:

        try:
            print("CLEANUP: STOP CAMERA")
            sensor.stop()
            print("CAMERA STOP OK")

        except Exception as e:
            print("CAMERA STOP ERROR:", repr(e))

        camera_started = False

    # 关闭显示设备
    if display_started:

        try:
            print("CLEANUP: DEINIT DISPLAY")
            Display.deinit()
            print("DISPLAY DEINIT OK")

        except Exception as e:
            print("DISPLAY DEINIT ERROR:", repr(e))

        display_started = False

    # 释放媒体管理器
    if media_started:

        try:
            print("CLEANUP: DEINIT MEDIA")
            MediaManager.deinit()
            print("MEDIA DEINIT OK")

        except Exception as e:
            print("MEDIA DEINIT ERROR:", repr(e))

        media_started = False

    print("CLEANUP FINISHED")


# ====================================================
# 四、主程序
# ====================================================

try:

    print("")
    print("================================")
    print("K230 CAMERA LIVE PREVIEW")
    print("================================")


    # ------------------------------------------------
    # STEP 1：摄像头初始化
    # ------------------------------------------------

    print("STEP 1: CAMERA INIT")

    sensor = Sensor(id=2)

    sensor.reset()

    sensor.set_framesize(
        width=WIDTH,
        height=HEIGHT,
        chn=CAM_CHN_ID_0
    )

    sensor.set_pixformat(Sensor.RGB565)

    print("STEP 1 OK: CAMERA INIT")


    # ------------------------------------------------
    # STEP 2：IDE 虚拟显示初始化
    # ------------------------------------------------

    print("STEP 2: DISPLAY INIT")

    Display.init(
        Display.VIRT,
        width=WIDTH,
        height=HEIGHT,
        fps=DISPLAY_FPS,
        to_ide=True,
        quality=DISPLAY_QUALITY
    )

    display_started = True

    print("STEP 2 OK: DISPLAY INIT")


    # ------------------------------------------------
    # STEP 3：媒体管理器初始化
    # ------------------------------------------------

    print("STEP 3: MEDIA INIT")

    MediaManager.init()

    media_started = True

    print("STEP 3 OK: MEDIA INIT")


    # ------------------------------------------------
    # STEP 4：启动摄像头
    # ------------------------------------------------

    print("STEP 4: BEFORE SENSOR RUN")

    sensor.run()

    camera_started = True

    print("STEP 4: AFTER SENSOR RUN")

    print("CAMERA START OK")


    # ------------------------------------------------
    # STEP 5：启动等待
    # ------------------------------------------------

    print("STEP 5.1: BEFORE WAIT")

    time.sleep_ms(100)

    print("STEP 5.2: AFTER WAIT")


    # ------------------------------------------------
    # STEP 6：首次图像采集
    # ------------------------------------------------

    print("STEP 6: BEFORE FIRST SNAPSHOT")

    snapshot_start = time.ticks_ms()

    img = sensor.snapshot()

    snapshot_cost = time.ticks_diff(
        time.ticks_ms(),
        snapshot_start
    )

    print("STEP 6: FIRST SNAPSHOT OK")

    print(
        "IMAGE SIZE:",
        img.width(),
        "x",
        img.height()
    )

    print(
        "SNAPSHOT COST:",
        snapshot_cost,
        "ms"
    )


    # ------------------------------------------------
    # STEP 7：首次 IDE 图像输出
    # ------------------------------------------------

    print("STEP 7: BEFORE FIRST SHOW")

    Display.show_image(img)

    print("STEP 7: FIRST SHOW OK")


    # ------------------------------------------------
    # STEP 8：进入实时预览
    # ------------------------------------------------

    print("STEP 8: IDE LIVE PREVIEW START")

    frame_count = 1

    last_print_time = time.ticks_ms()


    # =================================================
    # 五、实时采集与显示循环
    # =================================================

    while True:

        # --------------------------------------------
        # 1. 图像采集
        # --------------------------------------------

        if frame_count < DEBUG_FRAMES:

            print(
                "FRAME",
                frame_count + 1,
                ": BEFORE SNAPSHOT"
            )

        snapshot_start = time.ticks_ms()

        img = sensor.snapshot()

        snapshot_cost = time.ticks_diff(
            time.ticks_ms(),
            snapshot_start
        )

        if frame_count < DEBUG_FRAMES:

            print(
                "FRAME",
                frame_count + 1,
                ": SNAPSHOT OK",
                img.width(),
                "x",
                img.height()
            )

            print(
                "SNAPSHOT COST:",
                snapshot_cost,
                "ms"
            )


        # --------------------------------------------
        # 2. IDE 图像显示
        # --------------------------------------------

        if frame_count < DEBUG_FRAMES:

            print(
                "FRAME",
                frame_count + 1,
                ": BEFORE SHOW"
            )

        Display.show_image(img)

        if frame_count < DEBUG_FRAMES:

            print(
                "FRAME",
                frame_count + 1,
                ": SHOW OK"
            )


        # --------------------------------------------
        # 3. 帧数统计
        # --------------------------------------------

        frame_count += 1


        # --------------------------------------------
        # 4. FPS 统计
        # --------------------------------------------

        if frame_count % PRINT_INTERVAL == 0:

            current_time = time.ticks_ms()

            elapsed = time.ticks_diff(
                current_time,
                last_print_time
            )

            if elapsed > 0:

                actual_fps = (
                    PRINT_INTERVAL * 1000 / elapsed
                )

                print(
                    "LIVE PREVIEW:",
                    "FRAME =", frame_count,
                    "FPS =", round(actual_fps, 2),
                    "RESOLUTION =",
                    WIDTH,
                    "x",
                    HEIGHT
                )

            last_print_time = current_time


        # --------------------------------------------
        # 5. 短暂让出执行时间
        # --------------------------------------------

        time.sleep_ms(1)


# ====================================================
# 六、异常处理
# ====================================================

except KeyboardInterrupt:

    print("USER INTERRUPTED PREVIEW")


except Exception as e:

    print("================================")
    print("PREVIEW ERROR")
    print(repr(e))
    print("================================")


# ====================================================
# 七、释放资源
# ====================================================

finally:

    cleanup()

    print("================================")
    print("K230 PREVIEW PROGRAM FINISHED")
    print("================================")
