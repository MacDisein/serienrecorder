# coding=utf-8

# This file contains the SerienRecoder Series Planner
import os, time, datetime
from Components.config import config
from Tools.Directories import fileExists

from .SerienRecorderLogWriter import SRLogger
from .SerienRecorderDatabase import SRDatabase
from .SerienRecorderHelpers import STBHelpers, TimeHelpers, getDirname, toStr, runInThread, PY2

if PY2:
	import cPickle as pickle
else:
	import pickle

class serienRecSeriesPlanner:
	def __init__(self):
		from .SerienRecorder import getDataBaseFilePath
		self.database = SRDatabase(getDataBaseFilePath())

	def updatePlannerData(self):
		"""Generator for a CooperativeTask - downloads in worker threads, processes the data step by step."""
		webChannels = self.database.getActiveChannels()
		markers = self.database.getAllMarkerStatusForBoxID(config.plugins.serienRec.BoxID.value)

		SRLogger.writeLog("\nLaden der Serien-Planer Daten gestartet ...", True)

		plannerCacheSize = 2
		from .SerienRecorderSeriesServer import SeriesServer
		from twisted.internet.defer import DeferredList

		seriesServer = SeriesServer()
		downloads = [runInThread(seriesServer.doGetPlannerData, daypage, webChannels) for daypage in range(plannerCacheSize)]
		results = yield DeferredList(downloads, consumeErrors=True)

		try:
			for daypage, (successful, plannerData) in enumerate(results):
				if not successful:
					SRLogger.writeLog("Fehler beim Abrufen und Verarbeiten der Serien-Planer Daten [%s]\n" % str(daypage), True)
				elif plannerData:
					yield self.processPlannerDataStepwise(plannerData, markers, daypage, [])
		except Exception as e:
			print("[SerienRecorder] Processing planner data failed: %s" % str(e))
			SRLogger.writeLog("Fehler beim Abrufen oder Verarbeiten der Serien-Planer Daten")
		SRLogger.writeLog("... Laden der Serien-Planer Daten beendet\n", True)

	def processPlannerData(self, data, markers, daypage):
		if not data:
			return None, [[]]

		result = []
		for _ in self.processPlannerDataStepwise(data, markers, daypage, result):
			pass
		return result[0]

	def processPlannerDataStepwise(self, data, markers, daypage, result):
		"""Generator which appends (headDate, daylist) to result - Python 2 generators can't return a value."""
		daylist = [[]]

		headDate = [data["date"]]
		timers = self.database.getTimer(daypage)

		# Group the timers by FS-ID once instead of scanning the complete timer list for every event
		timersByFSID = {}
		for timer in timers:
			timersByFSID.setdefault(timer[0], []).append(timer)

		directories = {}
		for event in data["events"]:
			yield
			aufnahme = False
			# the planner data delivers the time as "HH:MM"
			(start_h, start_m) = event["time"].split(":")[:2]
			start_time = TimeHelpers.getUnixTimeWithDayOffset(start_h, start_m, daypage)

			serien_name = toStr(event["name"])
			sender = event["channel"]
			title = toStr(event["title"])
			staffel = event["season"]
			episode = event["episode"]
			serien_wlid = event["id"]
			serien_fsid = event["fs_id"]
			serien_info = event["info"]

			startTimeInt = int(start_time)
			for serienTimer in timersByFSID.get(serien_fsid, []):
				if serienTimer[2] == sender.lower() and (startTimeInt - 300) <= int(serienTimer[1]) < (startTimeInt + 300):
					aufnahme = True
					break

			# 0 = no marker, 1 = active marker, 2 = deactive marker
			marker_flag = 0
			if serien_fsid in markers:
				marker_flag = 1 if markers[serien_fsid] else 2

			staffel = str(staffel).zfill(2)
			episode = str(episode).zfill(2)

			##############################
			#
			# CHECK
			#
			# ueberprueft anhand des Seriennamen, Season, Episode ob die serie bereits auf der HDD existiert
			#
			seasonEpisodeString = "S%sE%s" % (str(staffel).zfill(2), str(episode).zfill(2))

			bereits_vorhanden = False
			if config.plugins.serienRec.sucheAufnahme.value:
				(dirname, dirname_serie) = getDirname(self.database, serien_name, serien_fsid, staffel)
				# Episode 0 means the episode number is unknown, in this case the title is part of the filename
				if str(episode).isdigit() and int(episode) == 0:
					bereits_vorhanden = STBHelpers.countEpisodeOnHDD(dirname, seasonEpisodeString, serien_name, False, title, directories) > 0
				else:
					bereits_vorhanden = STBHelpers.countEpisodeOnHDD(dirname, seasonEpisodeString, serien_name, False, None, directories) > 0

			title = "%s - %s" % (seasonEpisodeString, title)
			regional = False
			paytv = False
			neu = event["new"]
			prime = False
			transmissionTime = event["time"]
			daylist[0].append((regional, paytv, neu, prime, transmissionTime, serien_name, sender, staffel,
			                   episode, title, aufnahme, marker_flag, bereits_vorhanden, serien_wlid, serien_fsid, serien_info))

		print("[SerienRecorder] Found %s series for page %s" % (len(daylist[0]), str(daypage)))

		if headDate:
			d = headDate[0].split(',')
			d.reverse()
			key = d[0].strip()
			cache = self.loadPlannerData(1)
			cache.update({key: (headDate, daylist)})
			self.writePlannerData(1, cache)

		result.append((headDate, daylist))

	@staticmethod
	def writePlannerData(plannerType, cache):
		serienRecPlannerPath = "/var/cache/serienrecorder"

		if not os.path.exists(serienRecPlannerPath):
			try:
				os.makedirs(serienRecPlannerPath)
			except:
				pass
		if os.path.isdir(serienRecPlannerPath):
			plannerFilePath = "%s/planer_%s" % (serienRecPlannerPath, str(plannerType))
			try:
				os.chmod(plannerFilePath, 0o666)
			except:
				pass

			# Opening errors still propagate, only a failing dump is ignored (cache file)
			with open(plannerFilePath, "wb") as f:
				try:
					pickle.Pickler(f).dump(cache)
				except Exception:
					pass

			try:
				os.chmod("%s/planer_%s" % (serienRecPlannerPath, str(plannerType)), 0o666)
			except:
				pass

	@staticmethod
	def loadPlannerData(plannerType):
		cache = {}

		plannerFile = "/var/cache/serienrecorder/planer_%s" % str(plannerType)
		if fileExists(plannerFile):
			try:
				with open(plannerFile, "rb") as f:
					cache = pickle.Unpickler(f).load()
			except Exception:
				cache = {}

			try:
				d_now_str = time.strptime(time.strftime('%d.%m.%Y', datetime.datetime.now().timetuple()), '%d.%m.%Y')
				l = []
				for key in cache:
					if time.strptime(key, '%d.%m.%Y') < d_now_str: l.append(key)
				for key in l:
					del cache[key]
			except:
				pass

			if plannerType == 1:
				serienRecSeriesPlanner.optimizePlannerData(cache)

		return cache

	@staticmethod
	def optimizePlannerData(cache):
		if time.strftime('%H:%M', datetime.datetime.now().timetuple()) < '01:00':
			t_now = datetime.datetime.now().timetuple()
		else:
			t_now = (datetime.datetime.now() - datetime.timedelta(0, 3600)).timetuple()
		t_now_str = time.strftime('%H:%M', t_now)
		d_now_str = time.strftime('%d.%m.%Y', t_now)
		if d_now_str in cache:
			try:
				for a in cache[d_now_str][1]:
					l = []
					for b in a:
						if b[4] < t_now_str:
							l.append(b)
						else:
							break
					for b in l:
						a.remove(b)
			except:
				pass
