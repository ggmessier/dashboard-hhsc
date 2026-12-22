"""
Housing and homelessness system synthetic data dashboard callbacks file.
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


from dash import Input, Output, callback, dcc, ctx
import dash_bootstrap_components as dbc
from functools import reduce
import numpy as np
from src.analysis import DataAnalysisClass

def register_slider_callback(app, anlysObj):
    """
    Register callbacks for slider interactions
    """
        
    # Callback for all sliders - this would normally filter data based on slider values
    @app.callback(
        [Output('PeopleHeader', 'children'),
         Output('PeopleAccessSummHeader', 'children'),
         Output('PeopleAccessSummTenure', 'children'),
         Output('PeopleAccessSummUtilization', 'children'),
         Output('PeopleAccessSummReentries', 'children'),
         Output('PeopleAccessSummConsecPrgs', 'children'),
         Output('PeopleAccessSummShelterDays', 'children'),
         Output('PeopleAccessSummHousingDays', 'children'),
         Output('PeopleLocSummHeader', 'children'),
         Output('PeopleLocSummEntry', 'children'),
         Output('PeopleLocSummWhereIn', 'children'),
         Output('PeopleLocSummNumReentries', 'children'),
         Output('PeopleLocSummWhereReentry', 'children'),
         Output('PeopleLocSummWhereAbsence', 'children'),
         # The order of these slider elements must match anlysObj.get_slider_settings().
         Output('PeopleSliderTenure', 'value'),
         Output('PeopleSliderTenure', 'marks'),
         Output('PeopleSliderTenure', 'step'),
         Output('PeopleSliderTenure', 'min'),
         Output('PeopleSliderTenure', 'max'),
         Output('PeopleSliderUtilization', 'value'),
         Output('PeopleSliderUtilization', 'marks'),
         Output('PeopleSliderUtilization', 'step'),
         Output('PeopleSliderUtilization', 'min'),
         Output('PeopleSliderUtilization', 'max'),
         Output('PeopleSliderReentry', 'value'),
         Output('PeopleSliderReentry', 'marks'),
         Output('PeopleSliderReentry', 'step'),
         Output('PeopleSliderReentry', 'min'),
         Output('PeopleSliderReentry', 'max'),
         Output('PeopleSliderConsecutive', 'value'),
         Output('PeopleSliderConsecutive', 'marks'),
         Output('PeopleSliderConsecutive', 'step'),
         Output('PeopleSliderConsecutive', 'min'),
         Output('PeopleSliderConsecutive', 'max'),
         Output('PeopleSliderShelter', 'value'),
         Output('PeopleSliderShelter', 'marks'),
         Output('PeopleSliderShelter', 'step'),
         Output('PeopleSliderShelter', 'min'),
         Output('PeopleSliderShelter', 'max'),
         Output('PeopleSliderHousing', 'value'),
         Output('PeopleSliderHousing', 'marks'),
         Output('PeopleSliderHousing', 'step'),
         Output('PeopleSliderHousing', 'min'),
         Output('PeopleSliderHousing', 'max'),
         Output('PeopleUserProfileDropdown', 'value')
        ],
        [Input('PeopleSliderTenure', 'value'),
         Input('PeopleSliderUtilization', 'value'),
         Input('PeopleSliderReentry', 'value'),
         Input('PeopleSliderConsecutive', 'value'),
         Input('PeopleSliderShelter', 'value'),
         Input('PeopleSliderHousing', 'value'),
         Input('AnalysisDateRange', 'start_date'),
         Input('AnalysisDateRange', 'end_date'),
         Input('PeopleUserProfileDropdown', 'value')
        ]
    )
    def update_dashboard(sliderTenureValue, sliderUtilizationValue, sliderReentryValue, sliderConsecutiveValue, sliderShelterValue, sliderHousingValue, analysisDateRangeStartDate, analysisDateRangeEndDate, userProfileDropdownValue):

#        triggered = dash.callback_context.triggered
#        triggeredIds = [ trigger['prop_id'].split('.')[0] for trigger in triggered ]
#        triggeredIds = list(set(triggeredIds))

        triggeredIds = list(set(ctx.triggered_prop_ids.values()))

        sliderIds = [ 'PeopleSliderTenure', 'PeopleSliderUtilization', 'PeopleSliderReentry', 'PeopleSliderConsecutive', 'PeopleSliderShelter', 'PeopleSliderHousing']

        # Update slider values if a different system user profile has been selected.
        if 'PeopleUserProfileDropdown' in triggeredIds:
            # Be sure that the ordering of these variables matches what's returned by the 
            # object member function.
            ( 
                sliderTenureValue, 
                sliderUtilizationValue, 
                sliderReentryValue, 
                sliderConsecutiveValue, 
                sliderShelterValue, 
                sliderHousingValue   ) = anlysObj.get_init_people_slider_values()

            if userProfileDropdownValue == 'UserProfileHeavy':
                # Be sure that the ordering of these variables matches what's returned by the 
                # object member function.
                ( 
                    sliderTenureValue, 
                    sliderUtilizationValue, 
                    sliderShelterValue, 
                    sliderHousingValue   ) = anlysObj.get_user_profile_slider_values('UserProfileHeavy')

            if userProfileDropdownValue == 'UserProfileEpisodic':
                # Be sure that the ordering of these variables matches what's returned by the 
                # object member function.
                ( 
                    sliderTenureValue, 
                    sliderUtilizationValue  ) = anlysObj.get_user_profile_slider_values('UserProfileEpisodic')


        # Check to see if any of the slider values have changed.
        if np.isin(triggeredIds,sliderIds).sum() > 0 or 'PeopleUserProfileDropdown' in triggeredIds:
            def calc_cohort(tbl,col,vals):
                idx = ( tbl[col] >= vals[0] ) & ( tbl[col] <= vals[1] )
                return tbl.loc[idx].index.unique()

            cohorts = [ anlysObj.dRngCohort ]
            cohorts += [ calc_cohort(anlysObj.tblPeople,'Tenure',sliderTenureValue*30) ]        
            cohorts += [ calc_cohort(anlysObj.tblPeople,'UsagePct',sliderUtilizationValue) ]        
            cohorts += [ calc_cohort(anlysObj.tblPeople,'NReentries',sliderReentryValue) ]        
            cohorts += [ calc_cohort(anlysObj.tblPeople,'ConsecPrograms',sliderConsecutiveValue) ]        
            cohorts += [ calc_cohort(anlysObj.tblPeople,'NShelterDays',sliderShelterValue) ]        
            cohorts += [ calc_cohort(anlysObj.tblPeople,'NHousingDays',sliderHousingValue) ]        

            filteredCohort = reduce(np.intersect1d, cohorts)
            anlysObj.calc_people_access_summary(filteredCohort)
            anlysObj.calc_people_location_summary(filteredCohort)


        # Run this last so that a date range change always resets the interface.
        if 'AnalysisDateRange' in triggeredIds:

            startDate = np.datetime64( analysisDateRangeStartDate )
            endDate = np.datetime64( analysisDateRangeEndDate )

            anlysObj.set_date_range(startDate,endDate)
            anlysObj.gen_people_table_full_record()
            anlysObj.people_analysis()
            anlysObj.program_analysis()

            userProfileDropdownValue = None
            ( 
                sliderTenureValue, 
                sliderUtilizationValue, 
                sliderReentryValue, 
                sliderConsecutiveValue, 
                sliderShelterValue, 
                sliderHousingValue   ) = anlysObj.get_init_people_slider_values()


        retVal = [ anlysObj.peopleResults['PeopleHeader'] ]
        retVal += anlysObj.peopleResults['PeopleWho'].values()
        retVal += anlysObj.peopleResults['PeopleWhere'].values()
        
        # Add slider values and their marks/step/min/max properties
        retVal += [ sliderTenureValue ] + anlysObj.get_slider_settings('Tenure')
        retVal += [ sliderUtilizationValue ] + anlysObj.get_slider_settings('Utilization')
        retVal += [ sliderReentryValue ] + anlysObj.get_slider_settings('Reentries')
        retVal += [ sliderConsecutiveValue ] + anlysObj.get_slider_settings('ConsecutivePrograms')
        retVal += [ sliderShelterValue ] + anlysObj.get_slider_settings('ShelterDays')
        retVal += [ sliderHousingValue ] + anlysObj.get_slider_settings('HousingDays')
        retVal += [ userProfileDropdownValue ]

        return tuple(retVal)
