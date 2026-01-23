#!/usr/bin/python3
# -*- coding: utf-8 -*-
# @Time    : 2025/8/27 23:57
# @Author  : CorttChan
# @Email   : cortt.me@gmail.com
# @File    : archive.py

"""
ARCHIVE TASK CRON CMD
# timelapse archive task daily
0 1 * * * /usr/bin/python /home/corttchan/app/timelapse/archive.py
"""


import argparse
import imghdr
import json
import logging
import os
import subprocess
import urllib.parse as urlparse
import zipfile
from datetime import datetime, timedelta

import msal
import requests
import yaml

DELETE_DAY_BEFORE_NUM = 2

AUTHORITY = "https://login.microsoftonline.com/consumers"
REDIRECT_URI = "https://login.live.com/oauth20_desktop.srf"
API_UPLOAD_FILE = "https://graph.microsoft.com/v1.0/me/drive/items/root:/{}:/content"
API_UPLOAD_LARGE_FILE = "https://graph.microsoft.com/v1.0/me/drive/root:/{}:/createUploadSession"


cur_path = os.path.dirname(os.path.abspath(__file__))

logging.basicConfig(filename=os.path.join(cur_path, "archive.log"), level=logging.INFO,
                    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")

# handler1 = logging.StreamHandler()
# logger = logging.getLogger()
# logger.addHandler(handler1)

logging.info("timelapse files archive start.")

with open(os.path.join(cur_path, "config.yml"), "r", encoding="utf-8") as config_file:
    config = yaml.safe_load(config_file)

images_path = os.path.join(cur_path, config["IMAGES_FOLDER"])
archive_path = os.path.join(cur_path, config["ARCHIVE_FOLDER"])


def parse_authorization_code_response(uri: str):
    """Parse authorization grant response URI into a dict."""

    query = urlparse.urlparse(uri).query
    params = dict(urlparse.parse_qsl(query))

    if 'error' in params:
        raise ValueError(params['error'])
    return params


def get_token(app_id, scopes: str, re_auth=False):
    refresh_token = None
    scopes = scopes.split(" ")
    access_token_cache = msal.SerializableTokenCache()

    # 读取token文件
    token_file = os.path.join(cur_path, 'ms_graph_api_token.json')
    if os.path.exists(token_file) and not re_auth:
        with open(token_file, 'r', encoding='utf-8') as file:
            file_data = file.read()
            token_detail = json.loads(file_data)

        token_detail_key = list(token_detail['AccessToken'].keys())[0]
        token_expiration = datetime.fromtimestamp(int(token_detail['AccessToken'][token_detail_key]['expires_on']))

        if datetime.now() > token_expiration:
            logging.info(f"AccessToken已过期: {token_expiration.strftime('%Y-%m-%d %H:%M:%S')}")
            token_detail_key = list(token_detail['RefreshToken'].keys())[0]
            refresh_token = token_detail["RefreshToken"][token_detail_key]["secret"]
        else:
            access_token_cache.deserialize(file_data)

    client = msal.PublicClientApplication(client_id=app_id,
                                          authority=AUTHORITY,
                                          token_cache=access_token_cache)

    accounts = client.get_accounts()

    if refresh_token:
        token_response = client.acquire_token_by_refresh_token(refresh_token, scopes=scopes)
    elif accounts:
        token_response = client.acquire_token_silent(scopes, account=accounts[0])
    else:
        flow = client.initiate_auth_code_flow(scopes=scopes, redirect_uri=REDIRECT_URI, )
        auth_uri = flow["auth_uri"]

        print('请访问以下 URL 并授权:', auth_uri)
        response_url = input("输入重定向 URL: ")  # 输入浏览器中code字段值

        auth_response = parse_authorization_code_response(response_url)
        token_response = client.acquire_token_by_auth_code_flow(flow, auth_response, scopes=scopes)

    with open(token_file, 'w') as _f:
        _f.write(access_token_cache.serialize())

    return token_response["access_token"]


def upload(file, access_token):
    filename = os.path.basename(file)
    headers = {
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'text/plain'
    }

    with open(file, 'rb') as f:
        response = requests.put(
            url=API_UPLOAD_FILE.format(config["ONEDRIVE_ARCHIVE_FOLDER_PATH"] + "/" + filename),
            headers=headers,
            data=f.read()
        )

    if response.ok is True:
        logging.info('文件上传成功')
        return True
    else:
        logging.error(f'文件上传失败. response code: {response.status_code}', exc_info=True)
        return False


def large_upload(file, access_token):
    filename = os.path.basename(file)
    headers = {
        'Authorization': f'Bearer {access_token}',
        'Content-Type': 'application/json'
    }

    client = requests.Session()
    response = client.post(
        url=API_UPLOAD_LARGE_FILE.format(config["ONEDRIVE_ARCHIVE_FOLDER_PATH"] + "/" + filename),
        headers=headers,
        data=json.dumps({})
    )

    upload_url = response.json()["uploadUrl"]

    chunk_size = 320 * 1024 * 10  # 每块大小为320KB倍数
    total_size = os.path.getsize(file)

    with open(file, 'rb') as f:
        for start in range(0, total_size, chunk_size):
            end = min(start + chunk_size - 1, total_size - 1)
            headers = {
                "Content-Length": str(end - start + 1),
                "Content-Range": f"bytes {start}-{end}/{total_size}"
            }
            chunk_data = f.read(chunk_size)
            response = client.put(upload_url, headers=headers, data=chunk_data)
            # logging.info(response.json())

            # if response.status_code == 409:
            #     client.delete(url=upload_url)

            response.raise_for_status()

    logging.info(f"文件上传完毕: {filename}")
    return True


def delete():
    prev_day_time = datetime.now() + timedelta(days=-config["DELETE_DAY_BEFORE_NUM"])
    prev_day_date = prev_day_time.strftime('%Y-%m-%d')  # 格式化输出

    dir_path = os.path.join(images_path, prev_day_date)
    if os.path.exists(dir_path):
        for f in os.listdir(dir_path):
            f_path = os.path.join(dir_path, f)
            os.remove(f_path)
        os.removedirs(dir_path)
        logging.info(f"删除过期文件夹 - {dir_path}")


def archive(dir_path):
    output = os.path.join(archive_path, "{}.zip".format(os.path.basename(dir_path)))

    if os.path.exists(output):
        return output

    archive_zip = zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED)
    for root, dirs, files in os.walk(dir_path):
        relative_root = '' if root == dir_path else root.replace(dir_path, '') + os.sep  # 计算文件相对路径
        for filename in files:
            filepath = os.path.join(root, filename)
            if imghdr.what(filepath) is None:       # 过滤掉损坏的文件
                os.remove(filepath)
                continue
            archive_zip.write(filepath, relative_root + filename)  # 文件路径 压缩文件路径(相对路径)
    archive_zip.close()

    logging.info(f"图片归档完成 - {output}")
    return output


def merge_to_video(dir_path):
    input_path = os.path.join(dir_path, "image_%*.jpg")
    output_path = os.path.join(archive_path, "{}.mp4".format(os.path.basename(dir_path)))

    if os.path.exists(output_path):
        return output_path

    cmd = ["ffmpeg", "-r", "20", "-f", "image2", "-i", input_path, "-r", "10", "-err_detect", "ignore_err", output_path]
    p = subprocess.Popen(cmd)
    p.wait()
    if p.returncode != 0:
        logging.error(f"合并视频失败 - {output_path}")
        raise

    logging.info(f"合并视频完成 - {output_path}")
    return output_path


def update_manually():
    """上传指定日期文件"""
    logging.info("开始执行归档文件上传")
    token = get_token(config["APP_CLIENT_ID"], config["SCOPES"])
    for name in os.listdir(archive_path):
        file = os.path.join(archive_path, name)
        try:
            if large_upload(file, token):
                os.remove(file)
        except requests.HTTPError as e:
            logging.error(e)
            logging.error(f"文件上传失败: {os.path.basename(file)}")


def main(re_auth=False):
    # 查找上一天日期的文件夹
    prev_day_time = datetime.now() + timedelta(days=-1)

    # 前一天时间只保留 年-月-日
    prev_day_date = prev_day_time.strftime('%Y-%m-%d')  # 格式化输出
    dir_path = os.path.join(images_path, prev_day_date)

    if not os.path.exists(dir_path):
        logging.info(f"目录不存在 -- {dir_path}")
        return

    logging.info(f"归档目录 -- {dir_path}")

    # 打包图片文件
    archive_file = archive(dir_path)

    # 利用ffmpeg合并图片为视频文件
    video_file = merge_to_video(dir_path)

    token = get_token(config["APP_CLIENT_ID"], config["SCOPES"], re_auth=re_auth)

    for file in (video_file, archive_file):
        try:
            if large_upload(file, token):
                os.remove(file)
        except requests.HTTPError as e:
            logging.error(e)
            logging.error(f"文件上传失败: {os.path.basename(file)}")

    delete()

    logging.info("timelapse files archive complete.")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="间隔拍摄文件自动归档上传程序")
    parser.add_argument('-r', '--re_auth', action="store_true",
                        help="重新授权,用于onedrive令牌失效时的手动确认并补充上传之前失败的文件.")
    parser.add_argument('-m', '--manually', action="store_true",
                        help="手动执行上传, 用于执行计划任务时失败的上传文件.")

    args = parser.parse_args()
    if args.manually:
        update_manually()
    else:
        main(re_auth=args.re_auth)
