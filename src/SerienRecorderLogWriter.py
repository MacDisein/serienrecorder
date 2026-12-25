# coding=utf-8

# This file contain logger functions

from Components.config import config
from Screens.MessageBox import MessageBox
from Tools import Notifications
from Tools.Directories import fileExists

import os, shutil, datetime, time, threading

SERIENRECORDER_LOGFILENAME = "SerienRecorder.log"
SERIENRECORDER_LONG_LOGFILENAME = "SerienRecorder_%s%s%s%s%s.log"
SERIENRECORDER_TEST_LOGFILEPATH = "/usr/lib/enigma2/python/Plugins/Extensions/serienrecorder/TestLogs"

# Maps the log filter type to the config option which enables/disables this type
LOG_TYPE_SETTINGS = {
	"channels": "writeLogChannels",
	"allowedEpisodes": "writeLogAllowedEpisodes",
	"added": "writeLogAdded",
	"disk": "writeLogDisk",
	"timeRange": "writeLogTimeRange",
	"timeLimit": "writeLogTimeLimit",
	"timerDebug": "writeLogTimerDebug",
}

class SRLogger:
	# While a check is running the entries are collected and written to the file at the latest after this time (in seconds)
	FLUSH_INTERVAL = 2

	# writeLog() can be called from worker threads
	_lock = threading.RLock()
	_entries = []
	_flushTask = None

	def __init__(self):
		pass

	@classmethod
	def startBuffering(cls):
		"""Collects the log entries instead of opening the file for every line - main thread only."""
		if cls._flushTask is None:
			from twisted.internet.task import LoopingCall
			cls._flushTask = LoopingCall(cls.flush)
			cls._flushTask.start(cls.FLUSH_INTERVAL, now=False)

	@classmethod
	def stopBuffering(cls):
		if cls._flushTask is not None:
			cls._flushTask.stop()
			cls._flushTask = None
		cls.flush()

	@classmethod
	def flush(cls):
		"""Writes the collected entries - has to be called before the log file is read, copied or moved."""
		with cls._lock:
			while cls._entries:
				# The path can be changed in the settings while entries are waiting
				logFile = cls._entries[0][0]
				lines = []
				while cls._entries and cls._entries[0][0] == logFile:
					lines.append(cls._entries.pop(0)[1])
				try:
					cls._writeLines(logFile, lines)
				except Exception as e:
					print("[SerienRecorder] Error while writing to log file [%s]" % str(e))

	@classmethod
	def _writeLines(cls, logFile, lines):
		# If the configured path isn't writable the default path is used
		try:
			writeLogFile = open(logFile, 'a')
		except (IOError, OSError):
			writeLogFile = open(cls.getDefaultLogFilePath(), 'a')
		try:
			for line in lines:
				try:
					writeLogFile.write(line)
				except Exception as e:
					print("[SerienRecorder] Error while writing to log file [%s]" % str(e))
		finally:
			writeLogFile.close()

	@classmethod
	def _appendLogLine(cls, logFile, line):
		with cls._lock:
			cls._entries.append((logFile, line))
			if cls._flushTask is None:
				cls.flush()

	@classmethod
	def writeLog(cls, text, forceWrite=False):
		if not (config.plugins.serienRec.writeLog.value or forceWrite):
			return
		cls._appendLogLine(cls.getLogFilePath(), '%s\n' % text)

	@classmethod
	def writeLogFilter(cls, logtype, text, forceWrite=False):
		if not (config.plugins.serienRec.writeLog.value or forceWrite):
			return

		settingName = LOG_TYPE_SETTINGS.get(logtype)
		if settingName is not None and getattr(config.plugins.serienRec, settingName).value:
			cls._appendLogLine(cls.getLogFilePath(), '%s\n' % text)

	@classmethod
	def writeTestLog(cls, text):
		if not fileExists(SERIENRECORDER_TEST_LOGFILEPATH):
			open(SERIENRECORDER_TEST_LOGFILEPATH, 'w').close()

		try:
			with open(SERIENRECORDER_TEST_LOGFILEPATH, "a") as writeLogFile:
				writeLogFile.write('%s\n' % text)
		except Exception as e:
			print("[SerienRecorder] Error while writing test log [%s]" % str(e))

	@classmethod
	def checkFileAccess(cls):
		# überprüfe ob logFile als Datei erzeugt werden kann
		logFileValid = True

		if not os.path.exists(config.plugins.serienRec.LogFilePath.value):
			try:
				os.makedirs(config.plugins.serienRec.LogFilePath.value)
			except:
				logFileValid = False

		if not logFileValid:
			try:
				logFile = SRLogger.getLogFilePath()
				open(logFile, 'a').close()
			except:
				logFileValid = False

		if not logFileValid:
			logFile = SRLogger.getDefaultLogFilePath()
			Notifications.AddPopup(
				"Log-Datei kann nicht im angegebenen Pfad (%s) erzeugt werden.\n\nEs wird '%s' verwendet!" % (
				config.plugins.serienRec.LogFilePath.value, logFile), MessageBox.TYPE_INFO, timeout=10,
				id="checkFileAccess")

	@classmethod
	def reset(cls):
		cls.flush()
		log_filepath = SRLogger.getLogFilePath()

		if not config.plugins.serienRec.longLogFileName.value:
			# logFile leeren (renamed to .old)
			if fileExists(log_filepath):
				shutil.move(log_filepath,"%s.old" % log_filepath)
		else:
			lt = datetime.datetime.now() - datetime.timedelta(days=config.plugins.serienRec.deleteLogFilesOlderThan.value)
			for filename in os.listdir(config.plugins.serienRec.LogFilePath.value):
				long_logfile_filepath = os.path.join(config.plugins.serienRec.LogFilePath.value, filename)
				try:
					if (filename.find('SerienRecorder_') == 0) and (int(os.path.getmtime(long_logfile_filepath)) < int(lt.strftime("%s"))):
						os.remove(long_logfile_filepath)
				except:
					SRLogger.writeLog("Logdatei konnte nicht gelöscht werden: %s" % long_logfile_filepath, True)

		open(log_filepath, 'w').close()

	@classmethod
	def backup(cls):
		cls.flush()
		if config.plugins.serienRec.longLogFileName.value:
			lt = time.localtime()
			log_filepath = SRLogger.getLogFilePath()
			long_log_filepath = os.path.join(config.plugins.serienRec.LogFilePath.value, SERIENRECORDER_LONG_LOGFILENAME % (str(lt.tm_year), str(lt.tm_mon).zfill(2), str(lt.tm_mday).zfill(2), str(lt.tm_hour).zfill(2), str(lt.tm_min).zfill(2)))
			shutil.copy(log_filepath, long_log_filepath)

	@classmethod
	def getLogFilePath(cls):
		return os.path.join(config.plugins.serienRec.LogFilePath.value, SERIENRECORDER_LOGFILENAME)

	@classmethod
	def getDefaultLogFilePath(cls):
		return os.path.join(os.path.dirname(__file__), SERIENRECORDER_LOGFILENAME)
