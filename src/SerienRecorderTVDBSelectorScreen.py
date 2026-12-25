# coding=utf-8

# This file contains the SerienRecoder TVDB Selector Screen
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.GUIComponent import GUIComponent
from Screens.MessageBox import MessageBox

from enigma import eListboxPythonMultiContent, eListbox, gFont, RT_VALIGN_CENTER, RT_HALIGN_LEFT, RT_HALIGN_CENTER, RT_WRAP
from enigma import getDesktop

from twisted.internet import defer

from Tools.Directories import fileExists

from .SerienRecorderHelpers import PicLoader, toStr, downloadFile, runInThread, logFailure

import os

coverPixmaps = {}

def getCoverPixmap(path, width, height):
	# buildList() is called for every redraw of the list - decoding the cover again and again is slow
	key = (path, width, height)
	pixmap = coverPixmaps.get(key)
	if pixmap is None:
		if len(coverPixmaps) >= 40:
			coverPixmaps.clear()
		picloader = PicLoader(width, height)
		try:
			pixmap = picloader.load(path)
		finally:
			picloader.destroy()
		coverPixmaps[key] = pixmap
	return pixmap

class TVDBSelectorScreen(Screen):
	DESKTOP_WIDTH  = getDesktop(0).size().width()
	DESKTOP_HEIGHT = getDesktop(0).size().height()

	DIALOG_WIDTH = 680
	DIALOG_HEIGHT = DESKTOP_HEIGHT - 180

	skin = """
			<screen name="TVDBSelectorScreen" position="%d,%d" size="%d,%d" title="%s" backgroundColor="#26181d20">
				<widget name="headline" position="10,6" size="615,52" foregroundColor="green" backgroundColor="#26181d20" transparent="1" font="Regular;19" valign="center" halign="left" />
				<widget name="currentIndex" position="620,6" size="50,52" foregroundColor="#ffffff" backgroundColor="#26181d20" transparent="1" font="Regular;16" valign="center" halign="left" />
				<widget name="list" position="5,66" size="%d,%d" scrollbarMode="showOnDemand"/>
				<widget name="footer" position="10,%d" size="500,26" foregroundColor="green" backgroundColor="#26181d20" transparent="1" font="Regular;19" valign="center" halign="left" />
				<eLabel text="MENU" position="%d,%d" size="60,25" backgroundColor="#777777" valign="center" halign="center" font="Regular;18"/>
			</screen>""" % (50, 100, DIALOG_WIDTH, DIALOG_HEIGHT, "SerienRecorder TVDB ändern",
	                        DIALOG_WIDTH - 10, DIALOG_HEIGHT - 96,
                            DIALOG_HEIGHT - 28,
                            DIALOG_WIDTH - 65, DIALOG_HEIGHT - 28
	                        )

	def __init__(self, session, parent, selected_index, series_list):
		Screen.__init__(self, session)

		self._session = session
		self._parent = parent
		self._selected_index = selected_index
		self._series_list = series_list
		self._tempDir = '/tmp/serienrecorder/'
		self._searchResultList = []
		self._numberOfSearchResults = 0
		self._searchTerm = ""
		self._searchID = 0

		if not os.path.exists(self._tempDir):
			try:
				os.mkdir(self._tempDir)
			except OSError as e:
				print("[SerienRecorder] Temp-Verzeichnis kann nicht angelegt werden: %s" % str(e))

		self['headline'] = Label("Welche ID soll für die Serie gespeichert werden?")
		self['currentIndex'] = Label("%d/%d" % (self._selected_index + 1, len(self._series_list)))
		self['list'] = TVDBIDSelectorList()
		self['footer'] = Label("Suche wird ausgeführt...")

		self["actions"] = ActionMap(["SerienRecorderActions",], {
			"ok"    : self.keyOK,
			"green" : self.keyOK,
			"cancel": self.keyExit,
			"red"   : self.keyExit,
			"menu"  : self.menu,
			"nextBouquet": self.keyNextBouquet,
			"prevBouquet": self.keyPrevBouquet
		}, -1)

		self.onLayoutFinish.append(self.__onLayoutFinished)

	def __onLayoutFinished(self):
		self.doSearch(self._series_list[self._selected_index].serien_name)

	def doSearch(self, searchTerm):
		self._numberOfSearchResults = 0
		self._searchResultList = []
		self._searchTerm = searchTerm
		self._searchID += 1
		searchID = self._searchID

		self['list'].setList(self._searchResultList)
		if self._series_list[self._selected_index].serien_alias and len(self._series_list[self._selected_index].serien_alias) > 0:
			self['headline'].setText("%s (%s)" % (self._series_list[self._selected_index].serien_name, self._series_list[self._selected_index].serien_alias))
		else:
			self['headline'].setText(self._series_list[self._selected_index].serien_name)

		from .SerienRecorderSeriesServer import SeriesServer
		print("[SerienRecorder] Search TVDB series: " + str(self._searchTerm))

		def searchTVDBSeries(term):
			return SeriesServer().doSearchTVDBSeries(term)

		runInThread(searchTVDBSeries, self._searchTerm).addCallbacks(self.downloadCovers, self.searchFailed, callbackArgs=(searchID,), errbackArgs=(searchID,)).addErrback(logFailure)

	def isOutdated(self, searchID):
		# All attributes are removed when the screen is closed
		return getattr(self, '_searchID', None) != searchID

	def searchFailed(self, error, searchID):
		print("[SerienRecorder] TVDB search error = %s" % str(error))
		if not self.isOutdated(searchID):
			self['footer'].setText("Fehler bei der Suche nach Covern")

	def downloadCovers(self, searchResults, searchID):
		if self.isOutdated(searchID):
			return

		if searchResults is not None:
			self._numberOfSearchResults = len(searchResults)
			print("[SerienRecorder] Number of search results found = " + str(self._numberOfSearchResults))

			ds = defer.DeferredSemaphore(tokens=5)
			downloads = [ds.run(self.download, searchResult, searchID).addCallback(self.buildList, searchResult, searchID).addErrback(self.downloadFailed, searchResult, searchID) for searchResult in searchResults]
			defer.DeferredList(downloads).addErrback(self.dataError, searchID).addCallback(self.dataFinish, searchID)
		else:
			self['footer'].setText("Keine Cover gefunden!")

	def getCoverPath(self, searchResult):
		return self._tempDir + str(searchResult['tvdb_id']) + '.jpg'

	def download(self, searchResult, searchID):
		if self.isOutdated(searchID):
			return None

		path = self.getCoverPath(searchResult)
		print("[SerienRecorder] Temp cover path = " + path)
		if not fileExists(path):
			print("[SerienRecorder] Downloading cover %s => %s" % (searchResult['thumbnail'], path))
			return downloadFile(searchResult['thumbnail'], path)
		else:
			return True

	def downloadFailed(self, error, searchResult, searchID):
		if self.isOutdated(searchID):
			return

		# Remove a partial download, otherwise the cover would never be downloaded again
		path = self.getCoverPath(searchResult)
		try:
			if fileExists(path):
				os.remove(path)
		except OSError as e:
			print("[SerienRecorder] Unvollständiges Cover kann nicht entfernt werden: %s" % str(e))

		return self.buildList(None, searchResult, searchID)

	def buildList(self, data, searchResult, searchID):
		if self.isOutdated(searchID):
			return

		# The series server may return None for empty fields
		name = searchResult.get('name') or ''
		overview = searchResult.get('overview') or ''
		if not name:
			name = searchResult.get('original_name') or ''

		if not overview:
			overview = searchResult.get('original_overview') or ''

		self._searchResultList.append(((searchResult['tvdb_id'], searchResult.get('year'), name, overview, self.getCoverPath(searchResult)),))
		self['list'].setList(self._searchResultList)

	def dataError(self, error, searchID):
		print("[SerienRecorder] Cover download error = %s" % str(error))
		if self.isOutdated(searchID):
			return
		self['footer'].setText("Fehler beim Laden der Cover!")

	def dataFinish(self, res, searchID):
		if self.isOutdated(searchID):
			return

		self['footer'].setText("Es wurden %d Serien gefunden" % self._numberOfSearchResults)

		# Select row
		if self._series_list[self._selected_index].tvdb_id:
			try:
				tvdbIDs = [result[0][0] for result in self._searchResultList]
				idx = tvdbIDs.index(str(self._series_list[self._selected_index].tvdb_id))
				self['list'].moveToIndex(idx)
			except Exception:
				pass

	def keyOK(self):
		selectedRow = self['list'].getCurrent()
		if selectedRow:
			tvdb_id = selectedRow[0]
			self.setTVDBID(tvdb_id)

	def menu(self):
		menu_list = [("TVDB-ID eingeben", "enter_tvdb_id"), ("Cover aktualisieren", "reload_cover")]
		series = self._series_list[self._selected_index]
		if series.serien_alias and len(series.serien_alias) > 0:
			menu_list.append(("Mit Aliasnamen suchen", "search_with_alias"))

		matches = [" - ", ": "]
		if any([x in series.serien_name for x in matches]):
			if " - " in series.serien_name:
				menu_list.append(("Nach '%s' suchen" % series.serien_name[0:series.serien_name.find(" - ")], "search_substring"))
			else:
				menu_list.append(("Nach '%s' suchen" % series.serien_name[0:series.serien_name.find(": ")], "search_substring"))

		from Screens.ChoiceBox import ChoiceBox
		self.session.openWithCallback(self.menuCallback, ChoiceBox, title=self._searchTerm, list=menu_list)

	def menuCallback(self, ret):
		ret = ret and ret[1]
		if ret:
			series = self._series_list[self._selected_index]
			if ret == "enter_tvdb_id":
				self.enterTVDBID()
			elif ret == "reload_cover":
				from .SerienRecorder import getCover
				getCover(self._parent, series.serien_name, series.serien_fsid, False, True)
				self.close()
			elif ret == "search_with_alias":
				# If there are more than one alias they are separated by slashes
				# We will use the first alias only
				aliases = series.serien_alias.split("/")
				searchTerm = aliases[0]
				if searchTerm == self._searchTerm:
					searchTerm = series.serien_name
				self.doSearch(searchTerm)
			elif ret == "search_substring":
				if " - " in series.serien_name:
					searchTerm = series.serien_name[0:series.serien_name.find(" - ")]
				else:
					searchTerm = series.serien_name[0:series.serien_name.find(": ")]
				self.doSearch(searchTerm)

	def enterTVDBID(self):
		series = self._series_list[self._selected_index]
		# tvdb_id may be None or empty - only show it if it is a real number
		tvdb_id = series.tvdb_id
		tvdb_id_text = str(tvdb_id) if tvdb_id is not None and str(tvdb_id).isdigit() and int(tvdb_id) > 0 else ''
		from Screens.InputBox import InputBox
		from Components.Input import Input
		self.session.openWithCallback(self.setTVDBID, InputBox, title="TVDB-ID (zum Löschen eine 0 eingeben):",
		                              windowTitle="TVDB-ID hinzufügen/ändern", text=tvdb_id_text, type=Input.NUMBER)

	def setTVDBID(self, tvdb_id):
		if tvdb_id:
			from .SerienRecorderSeriesServer import SeriesServer
			if not SeriesServer().setTVDBID(self._series_list[self._selected_index].serien_id, tvdb_id):
				self.session.open(MessageBox, "Die TVDB-ID konnte nicht auf dem SerienServer geändert werden!", MessageBox.TYPE_ERROR, timeout=5)

			from .SerienRecorder import getCover
			getCover(self._parent, self._series_list[self._selected_index].serien_name, self._series_list[self._selected_index].serien_fsid, False, True)

		if len(self._series_list) <= 1 or self._selected_index == len(self._series_list) - 1:
			self.close()
		else:
			self.keyPrevBouquet()

	def cleanup(self, serien_id):
		# Iterate over a copy - removing from the list while iterating skips entries
		for series in list(self._series_list):
			if series.serien_id == serien_id:
				self._series_list.remove(series)

	def keyPrevBouquet(self):
		if self._selected_index < len(self._series_list) - 1:
			self._selected_index += 1
			self['currentIndex'].setText("%d/%d" % (self._selected_index + 1, len(self._series_list)))
			self['footer'].setText("Suche wird ausgeführt...")
			self.doSearch(self._series_list[self._selected_index].serien_name)

	def keyNextBouquet(self):
		if self._selected_index > 0:
			self._selected_index -= 1
			self['currentIndex'].setText("%d/%d" % (self._selected_index + 1, len(self._series_list)))
			self['footer'].setText("Suche wird ausgeführt...")
			self.doSearch(self._series_list[self._selected_index].serien_name)

	def keyExit(self):
		self.close()


class TVDBIDSelectorList(GUIComponent, object):
	GUI_WIDGET = eListbox

	def __init__(self):
		GUIComponent.__init__(self)
		self.l = eListboxPythonMultiContent()
		self.l.setFont(0, gFont("Regular", 19))
		self.l.setItemHeight(186)
		self.l.setBuildFunc(self.buildList)

	def buildList(self, entry):
		(tvdb_id, year, name, overview, path) = entry
		res = [None]

		# First column
		x, y, w, h = (5, 5, 120, 176)
		if fileExists(path):
			res.append((eListboxPythonMultiContent.TYPE_PIXMAP_ALPHATEST, x, y, w, h, getCoverPixmap(path, w, h)))
		else:
			res.append((eListboxPythonMultiContent.TYPE_TEXT, x, y, w, h, 0, RT_HALIGN_CENTER | RT_VALIGN_CENTER, "Ladefehler"))

		# Second column
		x, y, w, h = (150, 5, 515, 25)
		res.append((eListboxPythonMultiContent.TYPE_TEXT, x, y, w, h, 0, RT_HALIGN_LEFT | RT_VALIGN_CENTER, "%s" % str(tvdb_id)))
		res.append((eListboxPythonMultiContent.TYPE_TEXT, x, y + 30, w, h, 0, RT_HALIGN_LEFT | RT_VALIGN_CENTER, "%s" % toStr(name)))
		res.append((eListboxPythonMultiContent.TYPE_TEXT, x, y + 60, w, 110, 0, RT_HALIGN_LEFT | RT_WRAP, "%s" % toStr(overview)))
		return res

	def getCurrent(self):
		cur = self.l.getCurrentSelection()
		return cur and cur[0]

	def postWidgetCreate(self, instance):
		instance.setContent(self.l)
		self.instance.setWrapAround(True)

	def preWidgetRemove(self, instance):
		instance.setContent(None)

	def setList(self, list):
		self.l.setList(list)

	def moveToIndex(self, idx):
		self.instance.moveSelectionTo(idx)

	def getSelectionIndex(self):
		return self.l.getCurrentSelectionIndex()

	def getSelectedIndex(self):
		return self.l.getCurrentSelectionIndex()

	def selectionEnabled(self, enabled):
		if self.instance is not None:
			self.instance.setSelectionEnable(enabled)

	def pageUp(self):
		if self.instance is not None:
			self.instance.moveSelection(self.instance.pageUp)

	def pageDown(self):
		if self.instance is not None:
			self.instance.moveSelection(self.instance.pageDown)

	def up(self):
		if self.instance is not None:
			self.instance.moveSelection(self.instance.moveUp)

	def down(self):
		if self.instance is not None:
			self.instance.moveSelection(self.instance.moveDown)
