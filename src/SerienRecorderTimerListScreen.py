# coding=utf-8

# This file contains the SerienRecoder Timer-List Screen
from Screens.Screen import Screen
from Screens.HelpMenu import HelpableScreen
from Screens.MessageBox import MessageBox
from Components.ActionMap import ActionMap, HelpableActionMap
from Components.MenuList import MenuList
from Components.config import config, configfile

from enigma import ePicLoad, eListboxPythonMultiContent, gFont, RT_HALIGN_LEFT, loadPNG, RT_VALIGN_CENTER
from skin import parseColor
import time, re, os

from .SerienRecorderHelpers import PiconLoader, PicLoader, STBHelpers
from .SerienRecorderScreenHelpers import serienRecBaseScreen, updateMenuKeys, InitSkin, skinFactor
from .SerienRecorderDatabase import SRDatabase
from .SerienRecorderLogWriter import SRLogger
from .SerienRecorder import getDataBaseFilePath, getCover


class serienRecTimerListScreen(serienRecBaseScreen, Screen, HelpableScreen):
	def __init__(self, session):
		serienRecBaseScreen.__init__(self, session)
		Screen.__init__(self, session)
		HelpableScreen.__init__(self)
		self.skin = None
		self.session = session
		self.picload = ePicLoad()
		self.piconLoader = PiconLoader()
		self.WochenTag = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
		self.database = SRDatabase(getDataBaseFilePath())
		self.channelList = STBHelpers.buildSTBChannelList()
		self.lastSelectedFSID = None
		self.rowImages = None

		self["actions"] = HelpableActionMap(self, "SerienRecorderActions", {
			"ok": (self.keyOK, "Liste der erstellten Timer bearbeiten"),
			"cancel": (self.keyCancel, "Zurück zur Serienplaner-Ansicht"),
			"left": (self.keyLeft, "Zur vorherigen Seite blättern"),
			"right": (self.keyRight, "Zur nächsten Seite blättern"),
			"up": (self.keyUp, "Eine Zeile nach oben"),
			"down": (self.keyDown, "Eine Zeile nach unten"),
			"red": (self.keyRed, "Ausgewählten Timer löschen"),
			"green": (self.viewChange, "Sortierung ändern"),
			"yellow": (self.keyYellow, "Umschalten alle/nur aktive Timer anzeigen"),
			"blue": (self.keyBlue, "Alle noch ausstehenden Timer löschen"),
			"menu": (self.recSetup, "Menü für globale Einstellungen öffnen"),
			"startTeletext": (self.wunschliste, "Informationen zur ausgewählten Serie auf Wunschliste anzeigen"),
			"0"	: (self.readLogFile, "Log-File des letzten Suchlaufs anzeigen"),
			"3"		: (self.showProposalDB, "Liste der Serien/Staffel-Starts anzeigen"),
			"4"		: (self.serieInfo, "Informationen zur ausgewählten Serie anzeigen"),
			"6"		: (self.showConflicts, "Liste der Timer-Konflikte anzeigen"),
			"7"		: (self.showWishlist, "Merkzettel (vorgemerkte Folgen) anzeigen"),
			"8"		: (self.cleanUp, "Timerliste bereinigen"),
			"9"		: (self.dropAllTimer, "Alle Timer aus der Datenbank löschen"),
		}, -1)
		self.helpList[0][2].sort()

		self["helpActions"] = ActionMap(["SerienRecorderActions" ,], {
			# "ok"    : self.keyOK,
			"displayHelp"      : self.showHelp,
			"displayHelp_long" : self.showManual,
		}, 0)

		self.setupSkin()

		self.changesMade = False
		self.filter = True

		self.onLayoutFinish.append(self.readTimer)
		self.onClose.append(self.__onClose)
		self.onLayoutFinish.append(self.setSkinProperties)
			
	def setSkinProperties(self):
		super(self.__class__, self).setSkinProperties()

		self['text_red'].setText("Timer löschen")
		if config.plugins.serienRec.recordListView.value == 0:
			self['text_green'].setText("Neueste zuerst")
		elif config.plugins.serienRec.recordListView.value == 1:
			self['text_green'].setText("Älteste zuerst")
		self['text_ok'].setText("Liste bearbeiten")
		self['text_yellow'].setText("Zeige auch alte Timer")
		self['text_blue'].setText("Lösche neue Timer")
		self.num_bt_text[3][1] = "Bereinigen"
		self.num_bt_text[4][1] = "Datenbank leeren"

		super(self.__class__, self).startDisplayTimer()

	def setupSkin(self):
		InitSkin(self)

		self.chooseMenuList = MenuList([], enableWrapAround=True, content=eListboxPythonMultiContent)
		self.chooseMenuList.l.setFont(0, gFont('Regular', 20 + int(config.plugins.serienRec.listFontsize.value)))
		self.chooseMenuList.l.setItemHeight(int(56 *skinFactor))
		self['menu_list'] = self.chooseMenuList
		self['menu_list'].show()

		if config.plugins.serienRec.showCover.value:
			self['cover'].show()

		if not config.plugins.serienRec.showAllButtons.value:
			self['bt_red'].show()
			self['bt_green'].show()
			self['bt_ok'].show()
			self['bt_yellow'].show()
			self['bt_blue'].show()
			self['bt_exit'].show()
			self['bt_text'].show()
			self['bt_info'].show()
			self['bt_menu'].show()

			self['text_red'].show()
			self['text_green'].show()
			self['text_ok'].show()
			self['text_yellow'].show()
			self['text_blue'].show()
			self['text_0'].show()
			self['text_1'].show()
			self['text_2'].show()
			self['text_3'].show()
			self['text_4'].show()

	def updateMenuKeys(self):
		updateMenuKeys(self)

	def getCurrentSelection(self):
		if self['menu_list'].getCurrent() is None:
			return None, None, None

		serien_name = self['menu_list'].getCurrent()[0][0]
		serien_fsid = self['menu_list'].getCurrent()[0][10]
		serien_wlid = self.database.getMarkerWLID(serien_fsid)
		return serien_name, serien_wlid, serien_fsid

	def serieInfo(self):
		(serien_name, serien_wlid, serien_fsid) = self.getCurrentSelection()
		if serien_name and serien_wlid:
			from .SerienRecorderSeriesInfoScreen import serienRecShowInfo
			self.session.open(serienRecShowInfo, serien_name, serien_wlid, serien_fsid)

	def wunschliste(self):
		(serien_name, serien_wlid, serien_fsid) = self.getCurrentSelection()
		if serien_wlid:
			super(self.__class__, self).wunschliste(serien_fsid)

	def setupClose(self, result):
		super(self.__class__, self).setupClose(result)
		if result[1]:
			self.readTimer()

	def viewChange(self):
		if config.plugins.serienRec.recordListView.value == 1:
			config.plugins.serienRec.recordListView.value = 0
			self['text_green'].setText("Neueste zuerst")
		else:
			config.plugins.serienRec.recordListView.value = 1
			self['text_green'].setText("Älteste zuerst")
		config.plugins.serienRec.recordListView.save()
		configfile.save()
		self.readTimer()

	def readTimer(self, showTitle=True):
		current_time = int(time.time())
		self['title'].setText("Lade Timer-Liste...")

		def loadTimer():
			print("[SerienRecorder] loadAllTimer")
			database = SRDatabase(getDataBaseFilePath())
			return database.getAllTimer(current_time if self.filter else None)

		def onLoadTimerSuccessful(timers):
			completedTimer = 0
			timerList = []
			self['title'].instance.setForegroundColor(parseColor("foreground"))

			for timer in timers:
				(row_id, serie, staffel, episode, title, start_time, stbRef, webChannel, eit, activeTimer, serien_fsid) = timer
				if int(start_time) < int(current_time):
					completedTimer += 1
					timerList.append((serie, staffel, episode, title, start_time, stbRef, webChannel, True, 0, bool(activeTimer), serien_fsid, row_id))
				else:
					timerList.append((serie, staffel, episode, title, start_time, stbRef, webChannel, False, eit, bool(activeTimer), serien_fsid, row_id))

			if showTitle:
				if self.filter:
					self['title'].setText("Timer-Liste: %s ausstehende Timer" % len(timerList))
				else:
					self['title'].setText("Timer-Liste: %s abgeschlossene und %s ausstehende Timer" % (completedTimer, len(timerList) - completedTimer))

			# start_time is the 5th element of the timer tuple
			timerList.sort(key=lambda t: int(t[4] or 0))
			if config.plugins.serienRec.recordListView.value == 1:
				timerList.reverse()

			self.chooseMenuList.setList(list(map(self.buildList, timerList)))
			if len(timerList) == 0:
				if showTitle:
					self['title'].setText("Timer-Liste: 0 ausstehende Timer")

			self.getCover()

		def onLoadTimerFailed(error=None):
			print("[SerienRecorder] Laden der Timer-Liste fehlgeschlagen: %s" % str(error))
			self['title'].setText("Fehler beim Laden der Timer-Liste")

		import twisted.python.runtime
		if twisted.python.runtime.platform.supportsThreads():
			from twisted.internet.threads import deferToThread
			deferToThread(loadTimer).addCallback(onLoadTimerSuccessful).addErrback(onLoadTimerFailed)
		else:
			timers = loadTimer()
			onLoadTimerSuccessful(timers)

	def getRowImages(self):
		# The images of a row never change - load them only once per screen
		if self.rowImages is None:
			imagesPath = "%s/images" % os.path.dirname(__file__)
			self.rowImages = {
				"none": loadPNG("%s/black.png" % imagesPath),
				"timer": loadPNG("%s/timer.png" % imagesPath),
			}
		return self.rowImages

	def buildList(self, entry):
		(serie, staffel, episode, title, start_time, serviceRef, webChannel, completed, eit, activeTimer, serien_fsid, row_id) = entry
		start_time = int(start_time or 0)
		xtime = ''
		if start_time > 0:
			transmissionTime = time.localtime(start_time)
			xtime = time.strftime(self.WochenTag[transmissionTime.tm_wday] + ", %d.%m.%Y - %H:%M", transmissionTime)

		if start_time == 0 or title == 'dump':
			title = '(Manuell hinzugefügt !!)'
		xtitle = "S%sE%s - %s" % (str(staffel).zfill(2), str(episode).zfill(2), title)

		rowImages = self.getRowImages()
		imageTimer = rowImages["none"]

		channelName = webChannel
		if serviceRef:
			# getChannelByRef returns None if the channel is not part of a bouquet anymore
			stbChannelName = STBHelpers.getChannelByRef(self.channelList, serviceRef)
			if stbChannelName:
				channelName = stbChannelName

		if activeTimer:
			SerieColor = None
		else:
			SerieColor = parseColor("red").argb()

		foregroundColor = parseColor("foreground").argb()

		picon = rowImages["none"]

		if not completed:
			imageTimer = rowImages["timer"]

			if serviceRef and config.plugins.serienRec.showPicons.value != "0":
				# Get picon by reference or by name
				piconPath = self.piconLoader.getPicon(serviceRef if config.plugins.serienRec.showPicons.value == "1" else channelName)
				if piconPath:
					self.picloader = PicLoader(80 * skinFactor, 40 * skinFactor)
					picon = self.picloader.load(piconPath)
					self.picloader.destroy()

		return [entry,
				(eListboxPythonMultiContent.TYPE_PIXMAP_ALPHATEST, 5 * skinFactor, 5 * skinFactor, 80 * skinFactor, 40 * skinFactor, picon),
				(eListboxPythonMultiContent.TYPE_TEXT, 100 * skinFactor, 3 * skinFactor, 250 * skinFactor, 26 * skinFactor, 0, RT_HALIGN_LEFT | RT_VALIGN_CENTER, channelName, SerieColor, SerieColor),
				(eListboxPythonMultiContent.TYPE_TEXT, 100 * skinFactor, 27 * skinFactor, 220 * skinFactor, 26 * skinFactor, 0, RT_HALIGN_LEFT | RT_VALIGN_CENTER, xtime, foregroundColor, foregroundColor),
				(eListboxPythonMultiContent.TYPE_PIXMAP_ALPHATEST, 315 * skinFactor, 27 * skinFactor, 30 * skinFactor, 22 * skinFactor, imageTimer),
				(eListboxPythonMultiContent.TYPE_TEXT, 350 * skinFactor, 3 * skinFactor, 500 * skinFactor, 26 * skinFactor, 0, RT_HALIGN_LEFT | RT_VALIGN_CENTER, serie, SerieColor, SerieColor),
				(eListboxPythonMultiContent.TYPE_TEXT, 350 * skinFactor, 29 * skinFactor, 500 * skinFactor, 26 * skinFactor, 0, RT_HALIGN_LEFT | RT_VALIGN_CENTER, xtitle, foregroundColor, foregroundColor)
		        ]

	def keyOK(self):
		from .SerienRecorderEditTimerListScreen import serienRecEditTimerList
		self.session.open(serienRecEditTimerList)

	def callDeleteSelectedTimer(self, answer):
		if answer:
			current = self['menu_list'].getCurrent()
			if current is None:
				return
			(serien_name, staffel, episode, serien_title, serien_time, serviceRef, serien_channel,
			 completed, serien_eit, activeTimer, serien_fsid, row_id) = current[0]
			self.removeTimer(self.database, serien_name, serien_fsid, staffel, episode, serien_title, serien_time, serien_channel, serien_eit, row_id)
			self.changesMade = True
			self.readTimer(False)
			self['title'].instance.setForegroundColor(parseColor("red"))
			self['title'].setText("Timer '- %s -' gelöscht." % serien_name)
		else:
			return

	@staticmethod
	def removeTimer(database, serien_name, serien_fsid, staffel, episode, serien_title, serien_time, serien_channel, serien_eit = 0, row_id = None):

		markerType = database.getMarkerType(serien_fsid)
		if markerType is None:
			markerType = 1
		else:
			markerType = int(markerType)

		from .SerienRecorderTimer import serienRecTimer
		timerSeriesName = database.getMarkerTimerName(serien_fsid)
		title = serienRecTimer.getTimerName(serien_name, staffel, episode, serien_title, timerSeriesName, markerType)

		from .SerienRecorderTimer import serienRecBoxTimer
		removed = serienRecBoxTimer.removeTimerEntry(title, serien_time, serien_eit)
		if not removed:
			print("[SerienRecorder] enigma2 NOOOTTT removed")
		else:
			print("[SerienRecorder] enigma2 Timer removed.")

		if row_id:
			database.removeTimers([row_id])
		else:
			database.removeTimer(serien_fsid, staffel, episode, None, serien_time, serien_channel)

		seasonEpisodeString = "S%sE%s" % (str(staffel).zfill(2), str(episode).zfill(2))
		SRLogger.writeLogFilter("timerDebug", "Timer gelöscht: ' %s - %s - %s '" % (serien_name, seasonEpisodeString, serien_title))

	def keyRed(self):
		if self['menu_list'].getCurrent() is None:
			print("[SerienRecorder] Angelegte Timer Tabelle leer.")
			return

		(serien_name, staffel, episode, serien_title) = self['menu_list'].getCurrent()[0][:4]

		if config.plugins.serienRec.confirmOnDelete.value:
			title = re.sub(r"\Adump\Z", "(Manuell hinzugefügt !!)", serien_title)
			title = re.sub(r"\Awebdump\Z", "(Manuell übers Webinterface hinzugefügt !!)", title)
			self.session.openWithCallback(self.callDeleteSelectedTimer, MessageBox, "Soll der Timer für '%s - S%sE%s - %s' wirklich gelöscht werden?" %
			                              (serien_name, str(staffel).zfill(2), str(episode).zfill(2), title),
			                              MessageBox.TYPE_YESNO, default=False)
		else:
			self.callDeleteSelectedTimer(True)

	def keyYellow(self):
		if self.filter:
			self['text_yellow'].setText("Zeige nur neue Timer")
			self.filter = False
		else:
			self['text_yellow'].setText("Zeige auch alte Timer")
			self.filter = True
		self.readTimer()

	def keyBlue(self):
		if config.plugins.serienRec.confirmOnDelete.value:
			self.session.openWithCallback(self.removeRemainingTimerFromDB, MessageBox,
			                              "Sollen wirklich alle noch ausstehenden Timer von der Box und aus der Datenbank gelöscht werden?",
			                              MessageBox.TYPE_YESNO, default=False)
		else:
			self.removeRemainingTimerFromDB(True)

	def removeRemainingTimerFromDB(self, answer):
		if answer:
			current_time = int(time.time())
			timers = self.database.getAllTimer(current_time)
			for timer in timers:
				(row_id, serie, staffel, episode, title, start_time, stbRef, webChannel, eit, activeTimer, serien_fsid) = timer
				self.removeTimer(self.database, serie, serien_fsid, staffel, episode, title, start_time, webChannel, eit, row_id)

			self.changesMade = True
			self.readTimer(False)
			self['title'].instance.setForegroundColor(parseColor("red"))
			self['title'].setText("Alle noch ausstehenden Timer wurden gelöscht.")
		else:
			return

	def removeOldTimerFromDB(self, answer):
		if answer:
			self.database.removeAllOldTimer()
			self.database.rebuild()

			self.readTimer(False)
			self['title'].instance.setForegroundColor(parseColor("red"))
			self['title'].setText("Alle alten Timer wurden gelöscht.")
		else:
			return

	def dropAllTimer(self):
		if config.plugins.serienRec.confirmOnDelete.value:
			self.session.openWithCallback(self.removeOldTimerFromDB, MessageBox,
			                              "Sollen wirklich alle alten Timer aus der Datenbank gelöscht werden?",
			                              MessageBox.TYPE_YESNO,
			                              default=False)
		else:
			self.removeOldTimerFromDB(True)

	def cleanUp(self):
		numberOfOrphanTimers = self.database.countOrphanTimers()
		self.session.openWithCallback(self.removeOrphanTimerFromDB, MessageBox,
		                              "Es wurden %d Einträge in der Timer-Liste gefunden, für die kein Serien-Marker vorhanden ist, sollen diese Einträge gelöscht werden?" % numberOfOrphanTimers,
		                              MessageBox.TYPE_YESNO,
		                              default=False)

	def removeOrphanTimerFromDB(self, answer):
		if answer:
			self.database.removeOrphanTimers()
			self.database.rebuild()
		else:
			return

	def getCover(self):
		(serien_name, serien_wlid, serien_fsid) = self.getCurrentSelection()
		if serien_name and serien_wlid and serien_fsid and self.lastSelectedFSID != serien_fsid:
			getCover(self, serien_name, serien_fsid)
			# Avoid flickering while scrolling through timers of same series
			self.lastSelectedFSID = serien_fsid

	def keyLeft(self):
		self['menu_list'].pageUp()
		self.getCover()

	def keyRight(self):
		self['menu_list'].pageDown()
		self.getCover()

	def keyDown(self):
		self['menu_list'].down()
		self.getCover()

	def keyUp(self):
		self['menu_list'].up()
		self.getCover()

	def __onClose(self):
		self.stopDisplayTimer()

	def keyCancel(self):
		self.close(self.changesMade)
