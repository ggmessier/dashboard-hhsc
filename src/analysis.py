"""
Housing and homelessness system synthetic data dashboard data analysis file.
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

import pandas as pd
import numpy as np
from src.database import ParquetDataManager

import logging
logger = logging.getLogger(__name__)    


def get_event_sequences(dBase: ParquetDataManager, tableName: str = "SystemData",
                        absenceThreshold: int = 180) -> (np.ndarray,np.ndarray):
    """
    Query a synthetic system level admin data file and construct a numpy array that contains
    all the program transitions for each person in that file.  The program transitions are
    returned in a numpy array with columns:
    0: PersonId number.
    1: ProviderId of the source program where the transition originates.
    2: ProviderId of the transitions destination program.
    3: The number of days the person remains in the destination program (duration).

    An initial system entry will have a source ProviderId of 0.  A final system exit will have a 
    destination ProviderId of 1 and a duration of 0.  All intake events also have a duration of
    0.

    An absence from the system is defined as a gap between program access that exceeds
    accessThreshold.  Absences are inserted into the numpy program transition array and
    are identified by ProviderId 2.  The duration of the absence is the number of days
    between program accesses.  Any absences of less than accessThreshold do not appear in the
    array.
    
    
    Args:
        dBase (ParquetDataManager): DuckDB database object.
        tablName (str): System level data table name that has been pre-loaded.
        accessThreshold (int): Threshold for number of days to define an absence from the system.
        
    Returns:
        NDArray[np.int_]: 4 column numpy array with 
        Dict[str, List[tuple]]: Dictionary with PersonId keys and chronological (ProviderId, StartDate) lists
    """
    try:
        
        query = f"""
        SELECT 
            PersonId,
            ProviderId,
            StartDate,
            EndDate,
            -- Calculate days since first start date for each person
            DATEDIFF('day', MIN(StartDate) OVER (PARTITION BY PersonId), StartDate) AS StartDay,
            -- Calculate duration in days
            DATEDIFF('day', StartDate, EndDate) AS Duration,
            -- Calculate gap between consecutive periods
            /*
                * COALESCE takes the first non-null value.  The first DATEDIFF will be null for the
                * last entry which has a gap value of 0.  LEAD pulls the value of the next row
                * of the column defined by the OVER statement.
                */
            COALESCE(
                DATEDIFF('day',
                    EndDate,
                    LEAD(StartDate) OVER (PARTITION BY PersonId ORDER BY StartDate, EndDate)
                ),
                0
            ) AS Gap
        FROM {tableName}
        WHERE StartDate IS NOT NULL
        ORDER BY PersonId, StartDate, EndDate
        """
        
        tbl = dBase.execute_query(query)

        tbl['Src'] = tbl.groupby('PersonId')['ProviderId'].shift(1,fill_value=0)
        net = tbl[[ 'PersonId', 'Src', 'ProviderId', 'Duration', 'Gap' ]].to_numpy()
        startDates = tbl['StartDate'].to_numpy(dtype='datetime64[D]')
        endDates = tbl['EndDate'].to_numpy(dtype='datetime64[D]')

        # Indices where a system exit entry needs to be inserted.
        idxExit = np.where(net[:-1,0] != net[1:,0])[0] + 1
        idxExit = np.r_[idxExit,len(net)]

        # Create system exit entries.
        exitEntries = np.empty((len(idxExit),4),dtype='int')
        exitEntries[:,0] = net[idxExit-1,0]  # Copy PersonId.
        exitEntries[:,1] = net[idxExit-1,2]  # Src node is final dst ProviderId.
        exitEntries[:,2] = 1 # Dst is 1 for all exits.
        exitEntries[:,3] = 0 # Exit event duration is zero.

        exitDates = startDates[idxExit-1] + net[idxExit-1,3].astype('timedelta64[D]')

        # Indices where a system absence needs to be inserted.
        idxAbs = np.where(net[:,4] > absenceThreshold)[0] + 1  # Test gap entries.
        net[idxAbs,1] = 2  # Src is 2 for all entries that follow absences.

        # Create absence entries.
        absEntries = np.empty((len(idxAbs),4),dtype='int')
        absEntries[:,0] = net[idxAbs,0]  # Copy PersonId.
        absEntries[:,2] = 2  # Dst is 2 for all absence entries.
        absEntries[:,1] = net[idxAbs-1,2]  # Absence src is previous dst.
        absEntries[:,3] = net[idxAbs-1,4]  # Duration is the gap time.

        absDates = endDates[idxAbs-1]  

        insRowPos = np.sort(np.r_[idxAbs,idxExit])  # Merge all row insertion indices.
        ogRowPos = np.arange(len(net),dtype='int')  # Original row indices.
        # For each value in ogRowPos, searchsorted() determines how many inserted rows have been passed.
        # This allows us to calculate the indices of the original rows in the new post-insert array.
        ogRowInsPos = ogRowPos + np.searchsorted(insRowPos,ogRowPos,side='right')

        netAll = np.empty((len(net)+len(insRowPos),4),dtype='int')  # Array for all rows.
        netAll[ogRowInsPos] = net[:,:4]  # Insert original rows.

        absMask = np.isin(insRowPos,idxAbs)  # Mask for the absence entry insertions.
        insRowPos += np.arange(len(insRowPos),dtype='int')  # New row n has had n rows inserted before it.
        netAll[ insRowPos[absMask] ] = absEntries
        netAll[ insRowPos[~absMask] ] = exitEntries

        datesAll = np.empty(len(net)+len(insRowPos),dtype='datetime64[D]')
        datesAll[ ogRowInsPos ] = startDates # + np.r_[0, net[:-1,3] ].astype('timedelta64[D]')
        datesAll[ insRowPos[absMask] ] = absDates
        datesAll[ insRowPos[~absMask] ] = exitDates

        logger.info(f"Successfully created the program transition table for {tableName}.")
        return netAll,datesAll
        
    except Exception as e:
        logger.error(f"Failed to create program transition table for {tableName}: {e}")
        raise





class DataAnalysisClass:
    """
    Class to consolidate HHSC data analysis and results storage.
    """


    def __init__(self, parquetFilePath: str, today: np.datetime64, startDate: np.datetime64, endDate: np.datetime64, absenceThresholdDays: int, userProfiles: dict):

        self.today = today
        self.userProfiles = userProfiles

        # Object for accessing DuckDB parquet file.
        tableName = 'HHSCData'
        self.dBase = ParquetDataManager()
        self.dBase.load_table(parquetFile=parquetFilePath,tableName=tableName)

        # Table with provider IDs, names and service types.
        query = f"""
        SELECT DISTINCT 
            ProviderId,
            ProviderName,
            ServiceType
        FROM {tableName}
        WHERE ProviderId IS NOT NULL AND ProviderName IS NOT NULL AND ServiceType IS NOT NULL
        ORDER BY ProviderId
        """        
        self.tblProvider = self.dBase.execute_query(query)
        logger.info(f"DataAnalysisClass: Created provider table with {len(self.tblProvider)} mappings")
        self.providerId2Name = dict( self.tblProvider[['ProviderId','ProviderName']].values )

        # arrEvents: Numpy array of event sequences for each person and the start date for each event.
        #   Columns: PersonId, src ProviderId, dst ProviderId, days in program.
        # eventDates: Numpy vector of start dates.
        self.arrEvents,self.eventDates = get_event_sequences(self.dBase,tableName,absenceThreshold = absenceThresholdDays)

        self.set_date_range(startDate,endDate)
        self.gen_people_table_full_record()
        self.people_analysis()
        self.program_analysis()


    def set_date_range(self,startDate,endDate):
        self.startDate = startDate
        self.endDate = endDate
        self.dRngEvents = ( self.eventDates >= self.startDate ) & ( self.eventDates <= self.endDate ) 
        self.dRngCohort = np.unique(self.arrEvents[self.dRngEvents,0])


    def program_analysis(self):
        """
        Init the data structure used for the dash layout programs tab.
        """

        self.programResults = {}


    def people_analysis(self):
        """
        Init the data structure used for the dash layout people tab.
        """

        def calc_tics(min,max,nTic):
            if max-min < nTic:
                incVal = 1
            else:
                incVal = int((max-min)/(nTic-1))
            return incVal, { int(x): f'{int(x)}' for x in np.arange(min,max+incVal,incVal,dtype='int') }

        def init_slider_dict(data,nTic):
            if isinstance( data, tuple ):
                min = data[0]
                max = data[1]
            else:
                min = data.min()
                max = data.max()
            step, marks = calc_tics(min,max,nTic)
            return { 'Min': min, 'Max': max, 'Initial': [ min, max ], 'Marks': marks, 'Step': step }
    
        self.peopleResults = {}
        nPop = len(self.tblPeople)

        winSizeDays = (self.endDate - self.startDate).astype(int)
#        self.peopleResults['PeopleHeader'] = f'{nPop:,} people in my community experienced homelessness in the last {int(winSizeDays/30)} month(s) and {winSizeDays%30} day(s).'
        self.peopleResults['PeopleHeader'] = f'{nPop:,} people in my community experienced homelessness in the selected date range.'

        # Initialize slider values with max and min values present in the data.
        self.peopleResults['PeopleSlider'] = {
            'Tenure':       init_slider_dict( ( 0, np.ceil(self.tblPeople.Tenure.max()) ), nTic=5),
            'Utilization':  init_slider_dict( self.tblPeople.UsagePct, nTic=5),
            'Reentries':    init_slider_dict( self.tblPeople.NReentries, nTic=5),
            'ConsecutivePrograms': init_slider_dict( self.tblPeople.ConsecPrograms, nTic=5),
            'ShelterDays':  init_slider_dict( self.tblPeople.NShelterDays, nTic=5),
            'HousingDays':  init_slider_dict( self.tblPeople.NHousingDays, nTic=5),
        }

        # Initialize people experience summary using the full cohort.
        self.calc_people_access_summary(self.dRngCohort)
        self.calc_people_location_summary(self.dRngCohort)


    def get_slider_settings(self,key):
        settings = [ self.peopleResults['PeopleSlider'][key]['Marks'] ]
        settings += [ self.peopleResults['PeopleSlider'][key]['Step'] ]
        settings += [ self.peopleResults['PeopleSlider'][key]['Min'] ]
        settings += [ self.peopleResults['PeopleSlider'][key]['Max'] ]
        return settings


    def get_init_people_slider_values(self):
        initVals = []
        for k in self.peopleResults['PeopleSlider'].keys():
            initVals += [ self.peopleResults['PeopleSlider'][k]['Initial'] ]
        return tuple(initVals)

    def get_user_profile_slider_values(self,profile):
        sliderVals = []
        for k in self.userProfiles[profile].keys():
            if self.userProfiles[profile][k] is not None:
                lowerBound = self.peopleResults['PeopleSlider'][k]['Min']
                upperBound = self.peopleResults['PeopleSlider'][k]['Max']
                sliderVal = (
                    int( self.userProfiles[profile][k]['Min'] * (upperBound-lowerBound)+lowerBound ),
                    int( self.userProfiles[profile][k]['Max'] * (upperBound-lowerBound)+lowerBound )
                )
                sliderVals += [ sliderVal ]
                
        return tuple(sliderVals)

    def calc_people_location_summary(self,anlysCohort):
        """
        Calculates a summary of where people access the HHSC.  This analysis is meant to update as the sliders are used
        to select a sub-group of the cohort selected by the date range object.
        Args:
          anlysCohort (np.ndarray): Vector of PersonIds for analysis.  This vector will be the full date range cohort 
            initially but may be reduced depending on the slider settings.
        """

        # Event analysis index for the events selected by the date range object and the anlysCohort.
        anlysIdx = self.dRngEvents & np.isin(self.arrEvents[:,0],anlysCohort)

        # The quicker numpy version of groupby functionality.
        # - np.diff produces a verctor of 1's whenever the PersonId number changes.
        # - np.flatnonzero returns the indices of the vector where elements are nonzero (ie. the 1 locations).
        # - Adding 1 and prepending 0 gives a vector of the first rows containing the first record of each PersonId.
        changeInPersonId = np.diff(self.arrEvents[anlysIdx,0])
        grpStart = np.r_[0,np.flatnonzero(changeInPersonId)+1]
        # - The last record for each PersonId is the start of the next PersonId.  
        grpEnd = np.r_[ grpStart[1:], np.sum(anlysIdx) ]

        nPeople = len( anlysCohort )
        if nPeople == 0:
            self.peopleResults['PeopleWhere'] = {}
            self.peopleResults['PeopleWhere']['Header'] = f'No people selected.'
            self.peopleResults['PeopleWhere']['FirstEntry'] = ''
            self.peopleResults['PeopleWhere']['InSystem'] = ''
            self.peopleResults['PeopleWhere']['NumReentries'] = ''
            self.peopleResults['PeopleWhere']['ReenterSystem'] = ''
            self.peopleResults['PeopleWhere']['SystemAbsence'] = ''
            return 

        sysEntry = np.zeros(nPeople,dtype='int')
        timeSpent = np.zeros(nPeople,dtype='int')
        sysExit = np.zeros(nPeople,dtype='int')

        def find_highest_weight(idx,weights):
            uniqueIdx, inverse = np.unique(idx, return_inverse=True)
            totals = np.bincount(inverse,weights=weights)
            maxPos = totals.argmax()
            return uniqueIdx[maxPos],totals[maxPos]

        # Per person analysis.
        for iV,iSt,iEd in zip(range(nPeople),grpStart,grpEnd):

            prsnEvents = self.arrEvents[anlysIdx][iSt:iEd]

            sysEntry[iV] = prsnEvents[:,2][0]
            sysExit[iV] = prsnEvents[:,1][-1]
            notAbsence = prsnEvents[:,2] != 2

            # Skip people who are absent for the entire date window.
            if len(prsnEvents[notAbsence]) > 0:
                timeSpent[iV],_ = find_highest_weight(prsnEvents[notAbsence,2],prsnEvents[notAbsence,3])

        def most_common(x):
            if len(x) == 0:
                return 0,0
            else:
                vals, cnts = np.unique(x,return_counts=True)
                biggest = np.argmax(cnts)
                return vals[biggest],cnts[biggest]

        entryPrg, entryPrgCnt = most_common(sysEntry[sysEntry > 2])
        mostTime, mostTimeCnt = most_common(timeSpent[ timeSpent != 0])

        # Overall analysis.
        nAbs = ( self.arrEvents[ anlysIdx, 2 ] == 2 ).sum()

        # Find most common departure point for absences.
        absExits = self.arrEvents[anlysIdx][ self.arrEvents[anlysIdx][:,2] == 2, 1 ]
        mostAbsExits, mostAbsExitsCnt = most_common(absExits[ absExits != 0 ])

        # Find most common entry point for absences.
        absEntries = self.arrEvents[anlysIdx][ self.arrEvents[anlysIdx][:,1] == 2, 2 ]
        mostAbsEntries, mostAbsEntriesCnt = most_common(absEntries[ absEntries != 0 ])

        def pct_str(x,y):
            return f'{x:,} / {y:,} ({100*x/y:.1f}%)'

        self.peopleResults['PeopleWhere'] = {}

        if nPeople == 0:
            self.peopleResults['PeopleWhere']['Header'] = f'No people selected.'
            self.peopleResults['PeopleWhere']['FirstEntry'] = ''
            self.peopleResults['PeopleWhere']['InSystem'] = ''
            self.peopleResults['PeopleWhere']['NumReentries'] = ''
            self.peopleResults['PeopleWhere']['ReenterSystem'] = ''
            self.peopleResults['PeopleWhere']['SystemAbsence'] = ''
            return


        self.peopleResults['PeopleWhere']['Header'] = f'Where are the most likely places to find these {nPeople:,} people:'
        self.peopleResults['PeopleWhere']['FirstEntry'] = f'{self.providerId2Name[entryPrg]} was the first system contact point for {pct_str(entryPrgCnt,nPeople)} people.'
        self.peopleResults['PeopleWhere']['InSystem'] = f'{self.providerId2Name[mostTime]} is where {pct_str(mostTimeCnt,nPeople)} people spend most of their time.'

        if nAbs > 0:
            self.peopleResults['PeopleWhere']['NumReentries'] = f'The {nPeople:,} people temporarily exit and then re-enter homelessness {nAbs:,} times:'
            self.peopleResults['PeopleWhere']['ReenterSystem'] = f'{self.providerId2Name[mostAbsEntries]} is where {pct_str(mostAbsEntriesCnt,nAbs)} re-entries occur.'
            self.peopleResults['PeopleWhere']['SystemAbsence'] = f'{self.providerId2Name[mostAbsExits]} is where {pct_str(mostAbsExitsCnt,nAbs)} temporary exits occur.'
        else:
            self.peopleResults['PeopleWhere']['NumReentries'] = f'None of the selected people have temporarily exited and re-entered homelessness.'
            self.peopleResults['PeopleWhere']['ReenterSystem'] = ''
            self.peopleResults['PeopleWhere']['SystemAbsence'] = ''



    def calc_people_access_summary(self,anlysCohort):
        """
        Calculates a summary of how people access the HHSC.  This analysis is meant to update as the sliders are used
        to select a sub-group of the cohort selected by the date range object.
        Args:
          anlysCohort (np.ndarray): Vector of PersonIds for analysis.  This vector will be the full date range cohort 
            initially but may be reduced depending on the slider settings.
        """


        nPeople = len( anlysCohort )
        nPop = len( self.tblPeople )

        self.peopleResults['PeopleWho'] = { 'Header': f'You have selected {nPeople:,} / {nPop:,} people with your sliders.  Here is their experience:' }

        def populate_stats(col,fmt,nPeople):
            if nPeople == 0:
                return 'N/A (avg), N/A (top 10%)'
            else:
                outStr = f'{fmt.format(x=col.mean())} (avg), '
                outStr += f'{fmt.format(x=col.quantile(0.9))} (top 10%)'
                return outStr

        self.peopleResults['PeopleWho']['Tenure'] = 'Days between first system entry and final system exit: '
        self.peopleResults['PeopleWho']['Tenure'] += populate_stats(self.tblPeople.loc[anlysCohort,'Tenure'],'{x:,.0f}',nPeople)

        self.peopleResults['PeopleWho']['Utilization'] = 'Percentage of time they used the system: '
        self.peopleResults['PeopleWho']['Utilization'] += populate_stats(self.tblPeople.loc[anlysCohort,'UsagePct'],'{x:.1f}%',nPeople)

        self.peopleResults['PeopleWho']['Reentries'] = 'Number of times they re-entered homelessness: '
        self.peopleResults['PeopleWho']['Reentries'] += populate_stats(self.tblPeople.loc[anlysCohort,'NReentries'],'{x:,.0f}',nPeople)

        self.peopleResults['PeopleWho']['ConsecutivePrograms'] = 'Number of transitions between agencies/programs: '
        self.peopleResults['PeopleWho']['ConsecutivePrograms'] += populate_stats(self.tblPeople.loc[anlysCohort,'ConsecPrograms'],'{x:,.0f}',nPeople)

        self.peopleResults['PeopleWho']['ShelterDays'] = 'Total number of days spent in shelter: '
        self.peopleResults['PeopleWho']['ShelterDays'] += populate_stats(self.tblPeople.loc[anlysCohort,'NShelterDays'],'{x:,.0f}',nPeople)

        self.peopleResults['PeopleWho']['HousingDays'] = 'Total number of days spent in housing: '
        self.peopleResults['PeopleWho']['HousingDays'] += populate_stats(self.tblPeople.loc[anlysCohort,'NHousingDays'],'{x:,.0f}',nPeople)


    def gen_people_table_full_record(self):
        """
        Creates a per-person table of system access metrics for the people selected by the date range sliders
        but using their entire system record.
        """

        shelterIds = self.tblProvider.loc[self.tblProvider.ServiceType == 'Shelter']['ProviderId'].to_numpy()
        housingIds = self.tblProvider.loc[self.tblProvider.ServiceType == 'Housing']['ProviderId'].to_numpy()

        eventIdx = ( self.eventDates <= self.today ) & np.isin( self.arrEvents[:,0], self.dRngCohort )

        changeInPersonId = np.diff(self.arrEvents[eventIdx,0])
        grpStart = np.r_[0,np.flatnonzero(changeInPersonId)+1]
        grpEnd = np.r_[ grpStart[1:], eventIdx.sum() ]
        nPeople = len(grpStart)

        tenure = np.zeros(nPeople,dtype='int')
        nReentry = np.zeros(nPeople,dtype='int')
        nPrg = np.zeros(nPeople,dtype='int')
        nShelterDays = np.zeros(nPeople,dtype='int')
        nHousingDays = np.zeros(nPeople,dtype='int')

        for iV,iSt,iEd in zip(range(nPeople),grpStart,grpEnd):
            
            prsnEvents = self.arrEvents[eventIdx][iSt:iEd]

            # Truncate any events that go past present day.
            prsnStartDate = min( self.eventDates[eventIdx][iSt:iEd] )
            prsnEndDate = max( self.eventDates[eventIdx][iSt:iEd] ) + prsnEvents[-1,3].astype('timedelta64[D]') 

            if prsnEndDate > self.today:
                tenure[iV] = (self.today - prsnStartDate).astype(int) + 1
                prsnEvents[-1,3] -= (prsnEndDate-self.today).astype(int)
            else:
                tenure[iV] = (prsnEndDate - prsnStartDate).astype(int) + 1

            # System re-entries follow absences with destination ID number 2.
            nReentry[iV] = ( prsnEvents[:,2] == 2 ).sum()

            # Ignore absences and count program use events with nonzero duration.
            nPrg[iV] = ( (prsnEvents[:,3] != 0) & (prsnEvents[:,2] != 2) ).sum()

            # Filter for shelters and sum program use duration.
            nShelterDays[iV] = prsnEvents[ np.isin(prsnEvents[:,2],shelterIds), 3].sum()

            # Filter for housing and sum program use duration.
            nHousingDays[iV] = prsnEvents[ np.isin(prsnEvents[:,2],housingIds), 3].sum()

        # Index by PersonId
        self.tblPeople = pd.DataFrame(index=self.arrEvents[eventIdx][grpStart,0])
        self.tblPeople['Tenure'] = tenure
        self.tblPeople['UsagePct'] = 100*(nShelterDays+nHousingDays)/tenure
        self.tblPeople['NReentries'] = nReentry
        self.tblPeople['ConsecPrograms'] = nPrg
        self.tblPeople['NShelterDays'] = nShelterDays
        self.tblPeople['NHousingDays'] = nHousingDays








    def gen_people_table_date_range_window(self):
        """
        Creates a per-person table of system access metrics using the events selected by the date sliders.
        """

        shelterIds = self.tblProvider.loc[self.tblProvider.ServiceType == 'Shelter']['ProviderId'].to_numpy()
        housingIds = self.tblProvider.loc[self.tblProvider.ServiceType == 'Housing']['ProviderId'].to_numpy()

        changeInPersonId = np.diff(self.arrEvents[self.dRngEvents,0])
        grpStart = np.r_[0,np.flatnonzero(changeInPersonId)+1]
        grpEnd = np.r_[ grpStart[1:], self.dRngEvents.sum() ]
        nPeople = len(grpStart)

        tenure = np.zeros(nPeople,dtype='int')
        nReentry = np.zeros(nPeople,dtype='int')
        nPrg = np.zeros(nPeople,dtype='int')
        nShelterDays = np.zeros(nPeople,dtype='int')
        nHousingDays = np.zeros(nPeople,dtype='int')

        for iV,iSt,iEd in zip(range(nPeople),grpStart,grpEnd):
            prsnEvents = self.arrEvents[self.dRngEvents][iSt:iEd]


            # The event date range filter will only accept events that start within the
            # date range.  Not ideal, probably should include all activity within the date
            # range, even if it starts outside of that range.

            # For now, just be sure to truncate events that go outside of the date range.
            prsnStartDate = min( self.eventDates[self.dRngEvents][iSt:iEd] )
            prsnEndDate = max( self.eventDates[self.dRngEvents][iSt:iEd] ) + prsnEvents[-1,3].astype('timedelta64[D]') 

            if prsnEndDate > self.endDate:
                tenure[iV] = (self.endDate - prsnStartDate).astype(int) + 1
                prsnEvents[-1,3] -= (prsnEndDate-self.endDate).astype(int)
            else:
                tenure[iV] = (prsnEndDate - prsnStartDate).astype(int) + 1

            # System re-entries follow absences with destination ID number 2.
            nReentry[iV] = ( prsnEvents[:,2] == 2 ).sum()

            # Ignore absences and count program use events with nonzero duration.
            nPrg[iV] = ( (prsnEvents[:,3] != 0) & (prsnEvents[:,2] != 2) ).sum()

            # Filter for shelters and sum program use duration.
            nShelterDays[iV] = prsnEvents[ np.isin(prsnEvents[:,2],shelterIds), 3].sum()

            # Filter for housing and sum program use duration.
            nHousingDays[iV] = prsnEvents[ np.isin(prsnEvents[:,2],housingIds), 3].sum()

        # Index by PersonId
        self.tblPeople = pd.DataFrame(index=self.arrEvents[self.dRngEvents][grpStart,0])
        self.tblPeople['Tenure'] = tenure
        self.tblPeople['UsagePct'] = 100*(nShelterDays+nHousingDays)/tenure
        self.tblPeople['NReentries'] = nReentry
        self.tblPeople['ConsecPrograms'] = nPrg
        self.tblPeople['NShelterDays'] = nShelterDays
        self.tblPeople['NHousingDays'] = nHousingDays






