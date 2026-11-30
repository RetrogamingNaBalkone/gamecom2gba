#ifndef SONIC_AUDIO_H
#define SONIC_AUDIO_H
void sonic_audio_init(void);
void sonic_audio_frame(void);
void sonic_sound(unsigned selector);
void sonic_music(unsigned id);
void sonic_music_pause(unsigned paused);
#endif
