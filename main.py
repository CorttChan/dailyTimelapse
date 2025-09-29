#!/usr/bin/python3
# -*- coding: utf-8 -*-
# @Time    : 2025/9/6 19:00
# @Author  : CorttChan
# @Email   : cortt.me@gmail.com
# @File    : main.py


import logging
import os
import re
import time
from datetime import datetime

import cv2
import yaml
from PIL import Image
from picamera2 import Picamera2

with open("config.yml", "r") as f:
    config = yaml.safe_dump(f)

cur_path = os.path.dirname(os.path.abspath(__file__))
images_path = os.path.join(cur_path, config["IMAGES_FOLDER"])

logging.basicConfig(filename=os.path.join(cur_path, "main.log"), level=logging.INFO,
                    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logging.info(f"定时拍摄开始, 间隔时间: {config['INTERVAL']}s")


def get_max_index(dir_path):
    files = os.listdir(dir_path)
    nums = list(map(lambda x: int(re.search(r'\d{4}', x).group()), files))
    nums.sort()
    max_num = nums[-1]
    return max_num


def init_camera():
    camera = Picamera2()
    camera_config = camera.create_still_configuration()
    camera.configure(camera_config)
    camera.start()

    return camera


def main():
    camera = init_camera()
    capture_file = camera.capture_file

    if config["WATERMARK"]:
        def capture_file(file):
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            data_array = camera.capture_array()
            cv2.putText(data_array, timestamp, config["WATERMARK_ORIGIN"], font,
                        config["WATERMARK_SCALE"], config["WATERMARK_COLOUR"], config["WATERMARK_THICKNESS"])
            img = Image.fromarray(data_array)
            img.save(file)

    font = cv2.FONT_HERSHEY_SIMPLEX
    image_number = 0

    dir_path = os.path.join(images_path, datetime.today().strftime('%Y-%m-%d'))
    if os.path.exists(os.path.join(dir_path, "image_0000.jpg")):
        image_number = get_max_index(dir_path) + 1
        logging.info(f"连续编号: {image_number:04d}")

    time.sleep(2)
    try:
        while True:
            dir_path = os.path.join(images_path, datetime.today().strftime('%Y-%m-%d'))
            try:
                os.makedirs(dir_path)
            except FileExistsError:
                pass
            else:
                image_number = 0

            image_path = os.path.join(dir_path, 'image_{0:04d}.jpg'.format(image_number))
            capture_file(image_path)

            image_number += 1
            time.sleep(config["INTERVAL"])
    except KeyboardInterrupt as e:
        print(e)
    finally:
        camera.close()
        logging.info(f"定时拍摄退出")


if __name__ == '__main__':
    main()
