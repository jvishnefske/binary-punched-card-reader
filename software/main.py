#!/usr/bin/python3

import wiringpi2
import signal, sys, os, time
import threading

import screentools

inputPins = [ 22, 23, 4, 17, 27 ]
shutdownPin = 3
helpMode = False
holeStates = [ 0 ] * len(inputPins)
pinStates = [ 0 ] * len(inputPins)

def display(msg, pronounced=None):
	if pronounced is None:
		pronounced = msg
	speak(pronounced)
	screentools.display(msg)

def speak(pronounced):
	os.system('espeak -ven "%s" 2>/dev/null | aplay -q > /dev/null 2>&1 &' % pronounced)

def sayGoodbyeAndExit(signal=None, frame=None, shutdown=False):
	display("Goodbye!")
	if shutdown:
		time.sleep(2)
		os.system('poweroff')
	os.system('reset')
	sys.exit(0)
	
def resetScreen():
	screentools.showIntro()
	if helpMode:
		screentools.showBinaryTable()
	else:
		screentools.showEncodingTable()

bonusChars = {
	27: '-',
	28: '!',
	29: ' '
}
escapeFlag = False

def holes_to_value(hole_states):
	"""The punched holes, most significant first, as a number (0-31)."""
	value = 0
	for digit in hole_states:
		value = value * 2 + int(digit)
	return value

def decode_value(value, escape):
	"""The text one card adds, and whether the next card is an escaped number.

	1-26 are the letters a-z, 27-29 the bonus characters, and 30 escapes the
	next card, which is then read as a decimal number.
	"""
	if escape:
		return str(value), False
	if value in bonusChars:
		return bonusChars[value], False
	if value == 30:
		return '', True
	return chr(value + ord('a') - 1), False

def read_card_once():
	"""Read every pin once; decode a card once it has passed all the sensors."""
	global holeStates, buffer, escapeFlag
	for (i, pin) in enumerate(inputPins):
		pinStates[i] = wiringpi2.digitalRead(pin)
		holeStates[i] = holeStates[i] or not pinStates[i]

	if sum(pinStates) == len(inputPins):
		if 0 < sum(holeStates) < len(inputPins):
			text, escapeFlag = decode_value(holes_to_value(holeStates), escapeFlag)
			buffer += text
		holeStates = [ 0 ] * len(inputPins)
		time.sleep(0.01)

def checkPins():
	while True:
		read_card_once()

buffer = ''
bufferReadTo = 0

def run_command(word):
	"""Act on a finished word: the secret codes, or read the word out."""
	global helpMode
	if word == 'uuddlrlrbas':
		helpMode = not helpMode
		if helpMode:
			display('I can help!')
		else:
			display('You can do it!')
		time.sleep(1)
		resetScreen()
	elif word == 'shutdown':
		sayGoodbyeAndExit(shutdown=True)
	elif word == 'shell':
		sayGoodbyeAndExit(shutdown=False)
	elif len(word) > 0:
		display(word)

def update_display():
	"""Show and speak each new character; run the word once no card is in the reader."""
	global buffer, bufferReadTo
	buffer_length = len(buffer)
	if bufferReadTo < buffer_length:
		if bufferReadTo == 0:
			screentools.clear()
		for counter, c in enumerate(buffer[bufferReadTo:buffer_length], start=1):
			display(buffer[0:bufferReadTo+counter], pronounced=c)
		bufferReadTo = buffer_length
	elif sum(pinStates) == 0:
		buffer = buffer.strip()
		run_command(buffer)
		bufferReadTo = 0
		buffer = ''

def main():
	signal.signal(signal.SIGTERM, sayGoodbyeAndExit)
	wiringpi2.wiringPiSetupGpio()

	for pin in inputPins:
		wiringpi2.pinMode(pin, 0)

	resetScreen()
	try:
		hardware_thread = threading.Thread(target=checkPins)
		hardware_thread.daemon = True
		hardware_thread.start()

		while True:
			update_display()
	except KeyboardInterrupt:
		sayGoodbyeAndExit()

if __name__ == '__main__':
	main()
