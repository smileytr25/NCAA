from enum import CONFORM
from operator import is_
import psycopg2
from flask import Flask, request, jsonify, Response
from flask_cors import CORS 
import pandas as pd 
import numpy as np 
import requests
from bs4 import BeautifulSoup
from io import StringIO
import matplotlib.pyplot as plt 
import os 
import pickle 
import json 
from datetime import datetime 
import time 
from pathlib import Path 
import joblib 
from scipy.interpolate import interp1d 
from selenium import webdriver 
from selenium.webdriver.chrome.options import Options 
from selenium.webdriver.chrome.service import Service 
from selenium.webdriver.common.by import By 
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from utility.db import get_db_connection

conn = get_db_connection()

players_box_df = pd.read_sql("SELECT * FROM players_box_w_conference", conn)
matchups_df = pd.read_sql("SELECT * FROM matchups_w_conference", conn)
conferences_df = pd.read_sql("SELECT * FROM conferences")
ap_poll = pd.read_sql("SELECT * FROM current_ap", conn)
logo_images_df = pd.read_sql("SELECT * FROM logo_images")
schedule_df = pd.read_sql("SELECT * FROM schedule", conn)
net_rankings_df = pd.read_sql("SELECT * FROM net_rankings", conn)
kenpom_rankings_df = pd.read_sql("SELECT * FROM kenpom_rankings", conn)

conferences = conferences_df.conference.unique().tolist()
players_box_df = players_box_df[players_box_df.player != 'School Totals']

conference_tournament_winners = None # Find a fix



