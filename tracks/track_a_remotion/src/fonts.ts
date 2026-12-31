import {loadFont as loadSpaceGrotesk} from '@remotion/google-fonts/SpaceGrotesk';
import {loadFont as loadInter} from '@remotion/google-fonts/Inter';
import {loadFont as loadNotoSansTelugu} from '@remotion/google-fonts/NotoSansTelugu';
import {loadFont as loadNotoSansTamil} from '@remotion/google-fonts/NotoSansTamil';
import {loadFont as loadNotoSansDevanagari} from '@remotion/google-fonts/NotoSansDevanagari';

const spaceGrotesk = loadSpaceGrotesk('normal', {
  weights: ['600', '700'],
  subsets: ['latin'],
});

const inter = loadInter('normal', {
  weights: ['400', '600', '700'],
  subsets: ['latin'],
});

const notoTelugu = loadNotoSansTelugu('normal', {
  weights: ['400', '700'],
  subsets: ['telugu'],
});

const notoTamil = loadNotoSansTamil('normal', {
  weights: ['400', '700'],
  subsets: ['tamil'],
});

const notoDevanagari = loadNotoSansDevanagari('normal', {
  weights: ['400', '700'],
  subsets: ['devanagari'],
});

export const getFontStack = (language: string): {display: string; body: string} => {
  const lang = (language || 'en').toLowerCase();
  if (lang.startsWith('te')) {
    return {
      display: `${notoTelugu.fontFamily}, ${spaceGrotesk.fontFamily}, sans-serif`,
      body: `${notoTelugu.fontFamily}, ${inter.fontFamily}, sans-serif`,
    };
  }
  if (lang.startsWith('ta')) {
    return {
      display: `${notoTamil.fontFamily}, ${spaceGrotesk.fontFamily}, sans-serif`,
      body: `${notoTamil.fontFamily}, ${inter.fontFamily}, sans-serif`,
    };
  }
  if (lang.startsWith('hi')) {
    return {
      display: `${notoDevanagari.fontFamily}, ${spaceGrotesk.fontFamily}, sans-serif`,
      body: `${notoDevanagari.fontFamily}, ${inter.fontFamily}, sans-serif`,
    };
  }
  return {
    display: `${spaceGrotesk.fontFamily}, ${inter.fontFamily}, sans-serif`,
    body: `${inter.fontFamily}, sans-serif`,
  };
};
