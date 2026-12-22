#%%
#%load_ext autoreload
#%autoreload 2

"""
Housing and homelessness system synthetic data dashboard main application file.
Copyright (C) 2026 Geoffrey Messier

This program is free software: you can redistribute it and/or modify it under the terms 
of the GNU General Public License as published by the Free Software Foundation, either 
version 3 of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; 
without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. 
See the GNU General Public License for more details.

You should have received a copy of the GNU General Public License along with this program. 
If not, see <https://www.gnu.org/licenses/>. 
"""

import sys

import dash
from dash import html, dcc, Input, Output
import dash_bootstrap_components as dbc
import plotly.graph_objs as go
import pandas as pd
import numpy as np
from src.layout import generate_sequence_fig, generate_people_tab, colors, integrate_tabs, generate_program_tab
from src.callbacks import register_slider_callback

from src.database import ParquetDataManager
from src.analysis import DataAnalysisClass 


#%%

# Initialize the analysis dates.
today = np.datetime64('2025-01-01','D')
initAnalysisWin = np.timedelta64(3*30,'D')

# System user profiles.
userProfiles = {
    'UserProfileHeavy' : {
        'Tenure': { 'Min': 0.25, 'Max': 1.0 },
        'Utilization': { 'Min': 0.5, 'Max': 1.0 },
        'Reentries': None,
        'ConsecutivePrograms': None,
        'ShelterDays': { 'Min': 0.5, 'Max': 1.0 },
        'HousingDays': { 'Min': 0.0, 'Max': 0.5 }
    },
    'UserProfileEpisodic' : {
        'Tenure': { 'Min': 0.75, 'Max': 1.0 },
        'Utilization': { 'Min': 0.0, 'Max': 0.25 },
        'Reentries': None,
        'ConsecutivePrograms': None,
        'ShelterDays': None,
        'HousingDays': None
    }
}



analysisObject = DataAnalysisClass(
    parquetFilePath = 'data/SHHAd-System-Level-2026_11_03.parquet',
    today = today,
    startDate = today - initAnalysisWin,
    endDate = today,
    absenceThresholdDays = 180,
    userProfiles = userProfiles
)

#%%
# Initialize the app with a Bootstrap theme
app = dash.Dash(__name__, external_stylesheets=[dbc.themes.BOOTSTRAP])
server = app.server


# Create dashboard layout.
#seqFig = generate_sequence_fig(analysisResults['Sequence'])
peopleTab = generate_people_tab(analysisObject.peopleResults)
programTab = generate_program_tab(analysisObject.programResults)
integrate_tabs(app,peopleTab,programTab,analysisObject,today)


# Register callbacks.
register_slider_callback(app,analysisObject)



if __name__ == '__main__':
    app.run(debug=True)

# %%
