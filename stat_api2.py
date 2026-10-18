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

