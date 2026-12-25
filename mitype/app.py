"""This is the Mitype main app script."""

import curses
import os
import sys
import time
import webbrowser

import mitype.signals
from mitype.calculations import (
    accuracy,
    first_index_at_which_strings_differ,
    get_space_count_after_ith_word,
    number_of_lines_to_fit_paragrah_in_window,
    speed_in_wpm,
    word_wrap,
)
from mitype.commandline import load_from_database, resolve_commandline_arguments
from mitype.history import save_history
from mitype.keycheck import (
    get_key_mapping,
    is_backspace,
    is_ctrl_backspace,
    is_ctrl_c,
    is_ctrl_t,
    is_enter,
    is_escape,
    is_left_arrow_key,
    is_resize,
    is_right_arrow_key,
    is_tab,
    is_valid_initial_key,
)
from mitype.timer import get_elapsed_minutes_since_first_keypress


class App:
    """Class for enclosing all methods required to run Mitype."""

    def __init__(self):
        """Initialize the application class."""
        # Start the parser
        raw_text, self.text_id = resolve_commandline_arguments()

        self.load_text(raw_text)

        self.key = ""
        self.window_height = 0
        self.window_width = 0
        self.number_of_lines_to_print_text = 0

        # Color mapping
        self.Color = None
        sys.stdout = sys.__stdout__
        # Set ESC delay to 0 (default 1 on linux)
        os.environ.setdefault("ESCDELAY", "0")

        # Start curses on main
        curses.wrapper(self.main)

    def load_text(self, raw_text):
        """Split the text and reset all variables related to the session.

        Args:
            raw_text (str): text to load.

        """
        # Split text into a 2D list of lines and words
        self.paragrahs_tokens = [line.split() for line in raw_text.splitlines()]
        # Reconstruct the paragraphs properly
        self.paragrahs = [" ".join(line) for line in self.paragrahs_tokens]

        # Creating a copy of the paragraphs to handle window resizing
        self.paragrahs_backup = self.paragrahs.copy()

        self.text = "\n".join(self.paragrahs)
        self.text_backup = self.text

        self.reset_test()

    def reset_test(self):
        """Reset data for the user's current input session."""

        # mode = 0 when in test
        # mode = 1 when in replay
        self.mode = 0

        # Stores keypress, time tuple
        self.key_strokes = []

        self.test_complete = False

        # Real-time speed, the value at the end of the test is the result
        # And a few other stats
        self.current_speed_wpm = 0
        self.accuracy = 0
        self.time_taken = 0
        self.reset_typing()

    def reset_typing(self):
        """Reset the data for current typing session."""
        # First valid key press
        self.first_key_pressed = False

        # Creating a 2D list to store each incorrectly typed key in each paragraph
        self.mistyped_keys_paragrah = []

        # Keep track of the paragrah index in text
        self.paragrah_index = 0

        # Initialization of the first paragraph
        self.load_paragrah()

        # Time at which test started
        self.start_time = 0
        # Time at which test ended
        self.end_time = 0

        self.total_chars_typed = 0
        self.total_words_typed = 0

    def load_paragrah(self):
        """Initialize the current paragraph."""

        # Current paragrah
        self.current_paragrah = self.paragrahs[self.paragrah_index]
        # Current paragraph tokens
        self.current_tokens = self.paragrahs_tokens[self.paragrah_index]
        # Keep track of the token index in text
        self.token_index = 0

        # Restrict current word length to a limit
        # Used to highlight once the limit is reached
        if self.current_tokens == []:
            self.current_word_limit = 0
        else:
            # limit is set to the length of largest word in paragrah + 5 for buffer
            self.current_word_limit = len(max(self.current_tokens, key=len)) + 5

        # Current typed word and entire string
        self.current_word = ""
        self.current_string = ""

        # Add a new list for the new paragraph
        self.mistyped_keys_paragrah.append([])

    def word_wrap_text(self):
        """Wrap each paragraph to fit the screen width."""
        self.paragrahs = [
            word_wrap(paragrah, self.window_width) for paragrah in self.paragrahs_backup
        ]
        self.current_paragrah = self.paragrahs[self.paragrah_index]

    def main(self, win):
        """Respond to user inputs.

        This is where the infinite loop is executed to continuously serve events.

        Args:
            win (any): Curses window object.
        """
        # Initialize windows
        self.initialize(win)

        while True:
            # Typing mode
            key = self.keyinput(win)

            if not self.first_key_pressed:
                if is_escape(key) or is_ctrl_c(key):
                    sys.exit(0)

                if is_left_arrow_key(key):
                    self.switch_text(win, -1)

                if is_right_arrow_key(key):
                    self.switch_text(win, 1)

            # Test mode
            if self.mode == 0:
                self.typing_mode(win, key)

            # Again mode
            else:
                # Tab to retry last test
                if is_tab(key):
                    win.clear()
                    self.reset_test()
                    curses.curs_set(1)
                    self.setup_print(win)
                    self.update_state(win)

                # Replay
                if is_enter(key):
                    self.replay(win)

                # Tweet result
                if is_ctrl_t(key):
                    self.share_result()

            # Refresh for changes to show up on window
            win.refresh()

    def initialize(self, win):
        """Configure the initial state of the curses interface.

        Args:
            win (any): Curses window.
        """
        self.window_height, self.window_width = self.get_dimensions(win)

        # This works by adding extra spaces to the text where needed
        self.word_wrap_text()

        # Check if we can fit text in current window after adding word wrap
        self.screen_size_check()

        curses.init_pair(1, curses.COLOR_WHITE, curses.COLOR_GREEN)
        curses.init_pair(2, curses.COLOR_WHITE, curses.COLOR_RED)
        curses.init_pair(3, curses.COLOR_WHITE, curses.COLOR_BLUE)
        curses.init_pair(4, curses.COLOR_WHITE, curses.COLOR_YELLOW)
        curses.init_pair(5, curses.COLOR_WHITE, curses.COLOR_CYAN)
        curses.init_pair(6, curses.COLOR_WHITE, curses.COLOR_MAGENTA)
        curses.init_pair(7, curses.COLOR_BLACK, curses.COLOR_WHITE)

        class Color:
            """Color mapping."""

            GREEN = curses.color_pair(1)
            RED = curses.color_pair(2)
            BLUE = curses.color_pair(3)
            YELLOW = curses.color_pair(4)
            CYAN = curses.color_pair(5)
            MAGENTA = curses.color_pair(6)
            BLACK = curses.color_pair(7)

        self.Color = Color

        # This sets input to be a non-blocking call and will block for 100ms
        # Returns -1 if no input found at the end of time
        win.nodelay(True)
        win.timeout(100)

        self.setup_print(win)

    def setup_print(self, win):
        """Print setup text at beginning of each typing session.

        Args:
            win (any): Curses window object.
        """
        win.addstr(0, 0, f" ID:{self.text_id} ", self.Color.CYAN)
        win.addstr(0, self.window_width // 2 - 4, " MITYPE ", self.Color.BLUE)
        win.move(2, 0)

        for paragrah in self.paragrahs:
            # Line break
            if paragrah == "":
                win.addstr("\n")
                continue
            # Text is printed BOLD initially
            win.addstr(paragrah, curses.A_BOLD)
            # Avoid a double line break if the paragraph ends exactly at the edge of the window width
            if win.getyx()[1] > 0:
                win.addstr("\n")

        self.print_realtime_wpm(win)

        # Set cursor position to beginning of text
        win.move(2, 0)
        curses.curs_set(1)

    def clear_line(self, win, line):
        """Clear a line on the window.

        Args:
            win (any): Curses window.
            line (int): Line number.
        """
        # Cursor advances to next cell after the character is printed
        # This causes scroll with addstr on the last line which is disabled
        # Hence using insstr instead
        win.insstr(line, 0, " " * self.window_width)

    def render_current_paragrah(self, win, index):
        """Renders the current paragraph.
        Args:
            win (any): Curses window object.
            index (int): index of the user's last correct key + 1

        Returns:
            (int, int): Tuple of y and x coordinates of the current cursor position.
        """

        already_written = self.current_paragrah[:index]
        error_written = self.current_paragrah[index : len(self.current_string)]
        not_written = self.current_paragrah[
            len(self.current_string) : len(self.current_paragrah)
        ]
        # Dimmed appearance for keys already written
        win.addstr(already_written, curses.A_DIM)
        # Rendered in red for incorrect keys
        win.addstr(error_written, self.Color.RED)
        cursor = win.getyx()
        # Bold rendering for characters not yet typed
        win.addstr(not_written, curses.A_BOLD)
        return cursor

    def update_state(self, win):
        """Report on typing session results.

        Args:
            win (any): Curses window.
        """
        self.clear_line(win, self.number_of_lines_to_print_text)
        self.clear_line(win, self.number_of_lines_to_print_text + 2)
        self.clear_line(win, self.number_of_lines_to_print_text + 4)

        # Highlight in RED if word reaches the word limit length
        if len(self.current_word) >= self.current_word_limit:
            win.addstr(
                self.number_of_lines_to_print_text,
                0,
                self.current_word,
                self.Color.RED,
            )
        else:
            win.addstr(self.number_of_lines_to_print_text, 0, self.current_word)

        index = first_index_at_which_strings_differ(
            self.current_string, self.current_paragrah
        )

        win.move(2, 0)
        for i in range(0, len(self.paragrahs)):
            # Line break
            if self.paragrahs[i] == "":
                win.addstr("\n")
                continue
            if i < self.paragrah_index:
                # Paragraph already written
                win.addstr(self.paragrahs[i], curses.A_DIM)
            elif i > self.paragrah_index:
                # Paragraph not yet written
                win.addstr(self.paragrahs[i], curses.A_BOLD)
            elif i == self.paragrah_index:
                cursor_y, cursor_x = self.render_current_paragrah(win, index)
            # Avoid a double line break if the paragraph ends exactly at the edge of the window width
            if win.getyx()[1] > 0:
                win.addstr("\n")
        win.move(cursor_y, cursor_x)

        # Check if difference was found
        if index < len(self.current_string) <= len(self.current_paragrah):
            self.mistyped_keys_paragrah[self.paragrah_index].append(
                len(self.current_string) - 1
            )
        # End of paragraph
        if index == len(self.current_paragrah):

            # Update the number of words typed for the calculation of typing speed
            self.total_words_typed += len(self.current_tokens)

            # No more paragraphs; end of session
            if self.paragrah_index == len(self.paragrahs) - 1:
                self.test_end(win)
            else:
                while True:
                    # Load the next paragraph
                    self.paragrah_index += 1
                    self.load_paragrah()

                    # Loop until a non-empty paragraph is found or there are no more paragraphs
                    if (
                        self.current_paragrah != ""
                        or len(self.paragrahs) - 1 == self.paragrah_index
                    ):
                        break

        win.refresh()

    def test_end(self, win):
        """Trigger at the end of the test.

        Display options for the user to choose at the end of the test.
        Display stats.

        Args:
            win (any): Curses window.
        """
        win.move(2, 0)

        for i in range(0, len(self.paragrahs)):
            paragrah = self.paragrahs[i]
            mistyped_keys = self.mistyped_keys_paragrah[i]
            if paragrah == "":
                win.addstr("\n")
                continue

            start_paragrah_y, _ = win.getyx()
            win.addstr(paragrah, curses.A_BOLD)

            end_paragrah_y, end_paragrah_x = win.getyx()
            if end_paragrah_x > 0:
                win.addstr("\n")
                end_paragrah_y += 1

            for key in mistyped_keys:
                # Highlight mistyped characters
                win.addstr(
                    start_paragrah_y + key // self.window_width,
                    key % self.window_width,
                    paragrah[key],
                    self.Color.RED,
                )

            win.move(end_paragrah_y, 0)

        curses.curs_set(0)

        # Calculate stats at the end of the test
        if self.mode == 0:
            self.current_speed_wpm = speed_in_wpm(
                [
                    token
                    for tokens in self.paragrahs_tokens
                    for token in tokens
                    if token != ""
                ],
                self.start_time,
            )
            total_chars_in_text = len("".join(self.paragrahs))
            wrongly_typed_chars = self.total_chars_typed - total_chars_in_text
            self.accuracy = accuracy(self.total_chars_typed, wrongly_typed_chars)
            self.time_taken = get_elapsed_minutes_since_first_keypress(self.start_time)

            self.mode = 1
            # Find time difference between the key strokes
            # The key_strokes list is storing the time at which the key is pressed
            for index in range(len(self.key_strokes) - 1, 0, -1):
                self.key_strokes[index][0] -= self.key_strokes[index - 1][0]

            self.key_strokes[0][0] = 0

        win.addstr(self.number_of_lines_to_print_text, 0, " Your typing speed is ")
        win.addstr(" " + str(self.current_speed_wpm) + " ", self.Color.MAGENTA)
        win.addstr(" WPM ")

        win.addstr(
            self.number_of_lines_to_print_text + 2,
            1,
            " Enter ",
            self.Color.BLACK,
        )
        win.addstr(" to see replay, ")

        win.addstr(" Tab ", self.Color.BLACK)
        win.addstr(" to retry.")

        win.addstr(
            self.number_of_lines_to_print_text + 3,
            1,
            " Arrow keys ",
            self.Color.BLACK,
        )
        win.addstr(" to change text.")

        win.addstr(
            self.number_of_lines_to_print_text + 4,
            1,
            " CTRL+T ",
            self.Color.BLACK,
        )
        win.addstr(" to tweet result.")

        self.print_stats(win)
        if not self.test_complete:
            win.refresh()
            save_history(self.text_id, self.current_speed_wpm, f"{self.accuracy:.2f}")
            self.test_complete = True
        self.reset_typing()

    def typing_mode(self, win, key):
        """Start recording typing session progress.

        Args:
            win (any): Curses window.
            key (str): First typed character of the session.
        """
        # Note start time when first valid key is pressed
        if not self.first_key_pressed and is_valid_initial_key(key):
            self.start_time = time.time()
            self.first_key_pressed = True

        if is_resize(key):
            self.resize(win)

        if not self.first_key_pressed:
            return

        self.key_strokes.append([time.time(), key])

        self.print_realtime_wpm(win)

        self.key_printer(win, key)

    @staticmethod
    def keyinput(win):
        """Retrieve next character of text input.

        Args:
            win (any): Curses window.

        Returns:
            str: Value of typed key.
        """
        key = ""
        try:
            key = win.get_wch()
            if isinstance(key, int):
                if key in (curses.KEY_BACKSPACE, curses.KEY_DC):
                    return "KEY_BACKSPACE"
                if key == curses.KEY_RESIZE:
                    return "KEY_RESIZE"
            return key
        except curses.error:
            return ""

    def key_printer(self, win, key):
        """Print required key to terminal.

        Args:
            win (any): Curses window object.
            key (str): Individual characters are returned as 1-character
                strings, and special keys such as function keys
                return longer strings containing a key name such as
                KEY_UP or ^G.
        """
        # Reset test
        if is_escape(key):
            self.reset_test()

        elif is_ctrl_c(key):
            sys.exit(0)

        # Handle resizing
        elif is_resize(key):
            self.resize(win)

        # Check for backspace
        elif is_backspace(key):
            self.erase_key()

        elif is_ctrl_backspace(key):
            self.erase_word()

        # Ignore spaces at the start of the word (Plover support)
        elif key == " " and len(self.current_word) < self.current_word_limit:
            self.total_chars_typed += 1
            if self.current_word != "":
                self.check_word()

        elif is_valid_initial_key(key):
            key = get_key_mapping(key)
            self.appendkey(key)
            self.total_chars_typed += 1

        # Update state of window
        self.update_state(win)

    def resize(self, win):
        """Respond to window resize events.

        Args:
            win (any): Curses window.
        """
        win.clear()

        self.window_height, self.window_width = self.get_dimensions(win)
        self.word_wrap_text()

        self.screen_size_check()

        self.print_realtime_wpm(win)
        self.setup_print(win)
        self.update_state(win)

    def print_stats(self, win):
        """Print the bottom stats bar after each run.

        Args:
            win (any): Curses window.
        """
        win.addstr(
            self.window_height - 1,
            0,
            f" WPM: {self.current_speed_wpm} ",
            self.Color.MAGENTA,
        )

        win.addstr(
            f" Time: {self.time_taken*60:.2f}s ",
            self.Color.GREEN,
        )

        win.addstr(
            f" Accuracy: {self.accuracy:.2f}% ",
            self.Color.CYAN,
        )

    def print_realtime_wpm(self, win):
        """Print realtime wpm during the test.

        Args:
            win (any): Curses window.
        """
        current_wpm = 0
        total_time = mitype.timer.get_elapsed_minutes_since_first_keypress(
            self.start_time,
        )
        if total_time != 0:
            words = self.current_string.split()
            word_count = len(words) + self.total_words_typed
            current_wpm = word_count / total_time

        win.addstr(
            0,
            self.window_width - 14,
            f" {current_wpm:.2f} ",
            self.Color.CYAN,
        )
        win.addstr(" WPM ")

    def replay(self, win):
        """Play out a recording of the user's last session.

        Args:
            win (any): Curses window.
        """
        win.clear()
        self.print_stats(win)
        win.addstr(self.number_of_lines_to_print_text + 2, 0, " " * self.window_width)
        curses.curs_set(1)

        win.addstr(
            0,
            self.window_width - 14,
            " " + str(self.current_speed_wpm) + " ",
            self.Color.CYAN,
        )
        win.addstr(" WPM ")

        self.setup_print(win)

        win.timeout(10)

        next_tick = time.time()
        for key in self.key_strokes:
            next_tick += key[0]
            wait_duration = max(0, next_tick - time.time())
            time.sleep(wait_duration)

            _key = self.keyinput(win)
            if is_escape(_key) or is_ctrl_c(_key):
                sys.exit(0)
            self.key_printer(win, key[1])
        win.timeout(100)

    def share_result(self):
        """Open a twitter intent on a browser."""
        message = (
            f"My typing speed is {self.current_speed_wpm} WPM!"
            "Know yours on mitype.\n"
            "https://pypi.org/project/mitype/ by @MithilPoojary\n"
            "#TypingTest"
        )

        # URL encode message
        message = message.replace("\n", "%0D").replace("#", "%23")
        url = "https://twitter.com/intent/tweet?text=" + message
        webbrowser.open(url, new=2)

    def switch_text(self, win, value):
        """Load next or previous text snippet from database.

        Args:
            win (any): Curses window.
            value (int): value to increase or decrement the text ID by.
        """
        if isinstance(self.text_id, str):
            return

        win.clear()
        self.text_id += value
        raw_text = load_from_database(self.text_id)[0]
        self.load_text(raw_text)
        self.word_wrap_text()

        self.setup_print(win)
        self.update_state(win)

    @staticmethod
    def get_dimensions(win):
        """Get the height and width of terminal.

        Args:
            win (any): Curses window object.

        Returns:
            (int, int): Tuple of height and width of terminal window.
        """
        return win.getmaxyx()

    def number_of_lines_to_fit_text_in_window(self):
        """Calculate the total number of lines to display all the paragraphs."""
        number_of_lines = 0
        for paragrah in self.paragrahs:
            if paragrah == "":
                number_of_lines += 1
            else:
                number_of_lines += number_of_lines_to_fit_paragrah_in_window(
                    paragrah, self.window_width
                )
        return number_of_lines

    def screen_size_check(self):
        """Check if screen size is enough to print text."""
        self.number_of_lines_to_print_text = (
            self.number_of_lines_to_fit_text_in_window() + 3
        )
        if self.number_of_lines_to_print_text + 7 >= self.window_height:
            curses.endwin()
            sys.stdout.write("Window too small to print given text")
            sys.exit(1)

    def appendkey(self, key):
        """Append a character to the end of the current word.

        Args:
            key (key): Character to append.
        """
        if len(self.current_word) < self.current_word_limit:
            self.current_word += key
            self.current_string += key

    def erase_key(self):
        """Erase the last typed character."""
        if len(self.current_word) > 0:
            self.current_word = self.current_word[:-1]
            self.current_string = self.current_string[:-1]

    def erase_word(self):
        """Erase the last typed word."""
        if len(self.current_word) > 0:
            index_word = self.current_word.rfind(" ")
            if index_word == -1:
                # Single word.
                word_length = len(self.current_speed_wpm)
                self.current_string = self.current_string[:-word_length]
                self.current_word = ""
            else:
                diff = len(self.current_word) - index_word
                self.current_word = self.current_word[:-diff]
                self.current_string = self.current_string[:-diff]

    def check_word(self):
        """Accept finalized word."""
        spc = get_space_count_after_ith_word(
            len(self.current_string), self.current_paragrah
        )
        if self.current_word == self.current_tokens[self.token_index]:
            self.token_index += 1
            self.current_word = ""
            self.current_string += spc * " "
        else:
            self.current_word += " "
            self.current_string += " "
